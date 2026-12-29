"""Read and edit the current memory of a DM3 showfile. The source file is never modified."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from . import params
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

    def fx_block(self, number: int) -> slice:
        start, size = self.sections["FX"].locate_block(_element("fx", number) + (("Param", 0),))
        return slice(start, start + size)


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
        return _spec(target, parameter).decode(current.locate(target, channel, parameter).read(current.data))

    def strip(self, target: str, number: int, names: Iterable[str] | None = None) -> dict[str, Any]:
        """All (or the named) settings of one channel, bus or unit."""
        names = _target(target).specs if names is None else names
        return {"number": number, **{p: self.value(number, p, target) for p in names}}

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

    def fx(self) -> list[dict[str, Any]]:
        current = self._current[0]
        result = self.overview("fx", _target("fx").specs)
        for item in result:
            for key, field in (("type", "PluginName"), ("preset", "LibraryName")):
                location, _ = current.sections["FX"].locate_field(
                    _element("fx", item["number"]) + (("Param", 0),), field)
                item[key] = location.read(current.data)
        return result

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
        for change in changes:
            key = (change.target, change.channel, change.parameter)
            if key in seen:
                raise ValueError(f"Repeated setting {change.parameter} for {change.target} {change.channel}")
            seen.add(key)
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
            os.link(temporary, target)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        if audit is not None:
            with open(f"{target}.audit.json", "x", encoding="utf-8") as file:
                json.dump(audit, file, indent=2, ensure_ascii=False)
        return target
