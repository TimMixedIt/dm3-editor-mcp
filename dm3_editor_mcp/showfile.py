"""Read and edit the current memory of a DM3 showfile. The source file is never modified."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from . import fx, params
from .params import Spec
from .mbdf import Budget, Container, FILE_TAG, FormatError, MAX_PROJECT_SIZE, MMS_TAGS, Record, Section

CURRENT_NAMES = ("CurrentBackupFile.bup", "CurrentBackupFile.bup.old")
SECTIONS = ("Mixing", "Processing", "FX")
CHANNEL, INPUT = "channel", "input"


@dataclass(frozen=True, slots=True)
class Change:
    """One setting. channel is the one-based number within the target (channel 1-16, mix 1-6, fx 1-2 ...)."""

    channel: int
    parameter: str
    value: str | int | float | bool
    target: str = CHANNEL


def _target(name: str) -> params.Target:
    if name not in params.TARGETS:
        raise ValueError(f"Unknown target {name!r}; one of {', '.join(params.TARGETS)}")
    return params.TARGETS[name]


def _spec(target: str, parameter: str) -> Spec:
    table = _target(target).specs
    if parameter not in table:
        raise ValueError(f"Unknown {target} parameter {parameter!r}; one of {', '.join(table)}")
    return table[parameter]


def _fx_param(kind: str, parameter: str) -> fx.Param:
    table = fx.PARAMETERS.get(kind, {})
    if parameter not in table:
        known = ", ".join(table) or "none (only type, bypass and mix_balance)"
        raise ValueError(f"Effect type {kind} has no setting {parameter!r}; known settings: {known}")
    return table[parameter]


def _element(target: str, number: int) -> tuple[tuple[str, int], ...]:
    entry = _target(target)
    if type(number) is not int or not 1 <= number <= entry.count:
        raise ValueError(f"{target} number must be between 1 and {entry.count}")
    return tuple((name, 0) for name in entry.path[:-1]) + ((entry.path[-1], number - 1),)


def _sections(container: Container, budget: Budget) -> dict[str, Section]:
    found: dict[str, list[Section]] = {name: [] for name in SECTIONS}
    for record in container.records:
        if record.tag in MMS_TAGS:
            section = Section.parse(container, record, budget)
            found.get(section.function, []).append(section)
    if any(len(matches) != 1 for matches in found.values()):
        raise FormatError(f"Missing or ambiguous section, expected one each of {', '.join(SECTIONS)}")
    return {name: matches[0] for name, matches in found.items()}


@dataclass(frozen=True, slots=True)
class _Current:
    record: Record
    data: bytes
    sections: dict[str, Section]

    def locate(self, target: str, number: int, parameter: str, *, writing: bool = False):
        spec = _spec(target, parameter)
        section = self.sections[_target(target).section]
        return section.locate(_element(target, number) + spec.path, spec.field, spec.shape, disjoint=writing)

    def fx_field(self, number: int, field: str):
        return self.sections["FX"].locate_field(_element("fx", number) + (("Param", 0),), field)[0]

    def fx_value(self, number: int, index: int):
        path = _element("fx", number) + (("Param", 0), ("Bank", 0))
        return self.sections["FX"].locate_field(path, "Value", index)[0]

    def fx_type(self, number: int) -> str:
        return self.fx_field(number, "PluginName").read(self.data)

    def fx_block(self, number: int) -> slice:
        start, size = self.sections["FX"].locate_block(_element("fx", number) + (("Param", 0),))
        return slice(start, start + size)


def _write_new(target: Path, data: bytes) -> None:
    """Create target without overwriting; a half-written file is removed again."""
    with open(target, "xb") as file:
        try:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        except BaseException:
            target.unlink(missing_ok=True)
            raise


def _fx_source(path: str | os.PathLike[str]) -> _Current:
    """The FX units of a .dm3f (current memory) or a .dm3s scene."""
    file = Path(path).expanduser()
    if not file.is_file():
        raise FormatError(f"Not a regular file: {file}")
    with file.open("rb") as handle:
        data = handle.read(MAX_PROJECT_SIZE + 1)
    budget = Budget()
    outer = Container.parse(data, budget)
    if outer.header.model != "DM3":
        raise FormatError("Expected a DM3 file")
    if outer.header.kind == "ProjectFile":
        return ShowFile(data)._current[0]
    return _Current(None, data, _sections(outer, budget))


class ShowFile:
    def __init__(self, data: bytes):
        budget = Budget()
        self._outer = Container.parse(bytes(data), budget)
        header = self._outer.header
        if header.kind != "ProjectFile" or header.model != "DM3":
            raise FormatError("Expected a DM3 MBDF ProjectFile (.dm3f)")
        found: dict[str, _Current] = {}
        for record in self._outer.records:
            if record.tag != FILE_TAG or record.group != "Current" or record.name not in CURRENT_NAMES:
                continue
            if record.name in found:
                raise FormatError(f"Duplicate current entry: {record.name}")
            inner = self._outer.open_entry(record, budget)
            found[record.name] = _Current(record, inner.data, _sections(inner, budget))
        if CURRENT_NAMES[0] not in found:
            raise FormatError("The current mixing backup is missing")
        self._current = tuple(found[name] for name in CURRENT_NAMES if name in found)

    @classmethod
    def open(cls, source: str | os.PathLike[str]) -> ShowFile:
        path = Path(source).expanduser()
        if not path.is_file():
            raise FormatError(f"Not a regular show file: {path}")
        with path.open("rb") as file:
            return cls(file.read(MAX_PROJECT_SIZE + 1))

    def to_bytes(self) -> bytes:
        return self._outer.data

    @property
    def channel_count(self) -> int:
        return self._current[0].sections["Mixing"].root.child("InputChannel").count

    def value(self, channel: int, parameter: str, target: str = CHANNEL) -> str | int | float | bool:
        current = self._current[0]
        if target == "fx" and parameter not in _target("fx").specs:
            if parameter == "type":
                return current.fx_type(channel)
            spec = _fx_param(current.fx_type(channel), parameter)
            return spec.decode(current.fx_value(channel, spec.index).read(current.data))
        return _spec(target, parameter).decode(current.locate(target, channel, parameter).read(current.data))

    def strip(self, target: str, number: int, names: Iterable[str] | None = None) -> dict[str, Any]:
        """All (or the named) settings of one channel, bus or unit."""
        names = _target(target).specs if names is None else names
        result = {"number": number, **{p: self.value(number, p, target) for p in names}}
        if target == "fx":
            kind = result["type"] = self.value(number, "type", target)
            current = self._current[0]
            result["preset"] = current.fx_field(number, "LibraryName").read(current.data)
            result["settings"] = {p: self.value(number, p, target) for p in fx.PARAMETERS.get(kind, {})}
        return result

    def overview(self, target: str, names: Iterable[str]) -> list[dict[str, Any]]:
        names = tuple(names)
        return [self.strip(target, n, names) for n in range(1, _target(target).count + 1)]

    def channel(self, number: int) -> dict[str, Any]:
        return self.strip(CHANNEL, number)

    def channels(self) -> list[dict[str, Any]]:
        return self.overview(CHANNEL, params.SUMMARY)

    def inputs(self) -> list[dict[str, Any]]:
        return self.overview(INPUT, params.INPUT)

    def buses(self) -> dict[str, list[dict[str, Any]]]:
        return {target: self.overview(target, ("name", "color", "fader", "on"))
                for target in ("stereo_input", "fx_return", "mix", "matrix", "stereo", "fx_bus")}

    def outputs(self) -> dict[str, list[str]]:
        """The source of every output port, in port order."""
        return {target: [self.value(n, "source", target) for n in range(1, _target(target).count + 1)]
                for target in ("omni_out", "dante_out")}

    def fx(self) -> list[dict[str, Any]]:
        return self.overview("fx", _target("fx").specs)

    def copy_fx(self, source: str | os.PathLike[str], source_unit: int, unit: int) -> tuple[ShowFile, dict[str, Any]]:
        """Take over effect type and all its settings from FX 1 or 2 of another DM3 file (.dm3f or .dm3s)."""
        origin = _fx_source(source)
        block = origin.data[origin.fx_block(source_unit)]
        replacements: dict[Record, bytes] = {}
        for current in self._current:
            if current.sections["FX"].schema_md5 != origin.sections["FX"].schema_md5:
                raise FormatError("The source file stores effects in a different layout")
            buffer = bytearray(current.data)
            buffer[current.fx_block(unit)] = block
            replacements[current.record] = bytes(buffer)
        before = self.fx()[unit - 1]
        result = ShowFile(self._outer.replace_entries(replacements))
        return result, {"target": "fx", "channel": unit, "parameter": "type",
                        "before": before["type"], "after": result.fx()[unit - 1]["type"],
                        "from": f"{Path(source).name} FX {source_unit}"}

    def edit(self, changes: Iterable[Change]) -> tuple[ShowFile, list[dict[str, Any]]]:
        """Apply a whole batch or nothing. Returns the new snapshot and the list of differences."""
        replacements: dict[Record, bytearray] = {}
        differences: list[dict[str, Any]] = []
        seen: set[tuple[str, int, str]] = set()
        types: dict[int, str] = {}  # effect types as they will be after this batch
        # A new effect type resets its settings, so types go first whatever the order in the batch.
        for change in sorted(changes, key=lambda c: (c.target, c.parameter) != ("fx", "type")):
            key = (change.target, change.channel, change.parameter)
            if key in seen:
                raise ValueError(f"Repeated setting {change.parameter} for {change.target} {change.channel}")
            seen.add(key)
            if change.target == "fx" and change.parameter not in _target("fx").specs:
                difference = self._edit_effect(change, types, replacements)
                if difference:
                    differences.append(difference)
                continue
            spec = _spec(change.target, change.parameter)
            new = spec.encode(change.parameter, change.value)
            before = self.value(change.channel, change.parameter, change.target)
            after = spec.decode(new)
            if before == after:
                continue
            for current in self._current:  # the .old copy gets the same value, as the Editor writes both
                buffer = replacements.setdefault(current.record, bytearray(current.data))
                current.locate(change.target, change.channel, change.parameter, writing=True).write(buffer, new)
            differences.append({"target": change.target, "channel": change.channel, "parameter": change.parameter,
                                "before": before, "after": after})
        if not differences:
            return self, []
        data = self._outer.replace_entries({record: bytes(buffer) for record, buffer in replacements.items()})
        result = ShowFile(data)
        for item in differences:
            if result.value(item["channel"], item["parameter"], item["target"]) != item["after"]:
                raise FormatError(f"Re-read did not verify {item['target']} {item['channel']} {item['parameter']}")
        return result, differences

    def _edit_effect(self, change: Change, types: dict[int, str],
                     replacements: dict[Record, bytearray]) -> dict[str, Any] | None:
        unit, name = change.channel, change.parameter
        _element("fx", unit)
        current_type = self._current[0].fx_type(unit)
        kind = types.get(unit, current_type)
        writes: list[tuple[str, int | str]] = []  # ("PluginName", text) or ("3", stored value)
        if name == "type":
            if change.value not in fx.DEFAULTS:
                raise ValueError(f"type must be one of {', '.join(fx.DEFAULTS)}")
            types[unit] = change.value
            if change.value == current_type:
                return None  # keeps the settings the show already has
            values = fx.DEFAULTS[change.value]
            writes = [("PluginName", change.value), ("LibraryName", change.value)]
            writes += [(str(i), values[i] if i < len(values) else 0) for i in range(fx.SIZE)]
            before, after = current_type, change.value
        else:
            spec = _fx_param(kind, name)
            raw = spec.encode(name, change.value)
            current = self._current[0]
            old = current.fx_value(unit, spec.index).read(current.data)
            if kind != current_type:
                old = (fx.DEFAULTS[kind] + (0,) * fx.SIZE)[spec.index]
            if raw == old:
                return None
            writes = [(str(spec.index), raw)]
            before, after = spec.decode(old), spec.decode(raw)
        for current in self._current:
            buffer = replacements.setdefault(current.record, bytearray(current.data))
            for field, value in writes:
                location = current.fx_value(unit, int(field)) if field.isdigit() else current.fx_field(unit, field)
                location.write(buffer, value)
        return {"target": "fx", "channel": unit, "parameter": name, "before": before, "after": after}

    def save_as(self, destination: str | os.PathLike[str], audit: Any = None) -> Path:
        """Write a new file atomically; an existing path is never overwritten."""
        target = Path(destination).expanduser()
        if target.suffix.lower() != ".dm3f":
            raise ValueError("The file name must end in .dm3f")
        temporary: Path | None = None
        try:
            with NamedTemporaryFile(dir=target.parent, prefix=f".{target.name}.", delete=False) as file:
                temporary = Path(file.name)
                file.write(self.to_bytes())
                file.flush()
                os.fsync(file.fileno())
            try:
                os.link(temporary, target)
            except FileExistsError:
                raise
            except OSError:  # no hard links here (network share, FAT or exFAT stick)
                _write_new(target, temporary.read_bytes())
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        if audit is not None:
            with open(f"{target}.audit.json", "x", encoding="utf-8") as file:
                json.dump(audit, file, indent=2, ensure_ascii=False)
        return target
