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
CHANNEL, INPUT = "channel", "input"  # targets of a Change


@dataclass(frozen=True, slots=True)
class Change:
    """One setting of an input channel (1-16) or, with target="input", of a rear input's head amp (1-16)."""

    channel: int
    parameter: str
    value: str | int | float | bool
    target: str = CHANNEL


def _spec(target: str, parameter: str) -> Spec:
    table = {CHANNEL: params.CHANNEL, INPUT: params.INPUT}[target]
    if parameter not in table:
        raise ValueError(f"Unknown {target} parameter {parameter!r}; one of {', '.join(table)}")
    return table[parameter]


@dataclass(frozen=True, slots=True)
class _Current:
    record: Record
    data: bytes
    mixing: Section
    processing: Section

    def locate(self, target: str, number: int, parameter: str, *, writing: bool = False):
        spec = _spec(target, parameter)
        if target == CHANNEL:
            section, root = self.mixing, (("InputChannel", number - 1),)
            count = section.root.child("InputChannel").count
        else:
            section, root = self.processing, (("BuiltIn", 0), ("InputPort", number - 1))
            count = section.root.child("BuiltIn").child("InputPort").count
        if type(number) is not int or not 1 <= number <= count:
            raise ValueError(f"Input {target} must be between 1 and {count}")
        return section.locate(root + spec.path, spec.field, spec.shape, disjoint=writing)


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
            sections: dict[str, list[Section]] = {"Mixing": [], "Processing": []}
            for r in inner.records:
                if r.tag in MMS_TAGS:
                    section = Section.parse(inner, r, budget)
                    sections.get(section.function, []).append(section)
            if any(len(matches) != 1 for matches in sections.values()):
                raise FormatError("Missing or ambiguous Mixing or Processing section")
            found[record.name] = _Current(record, inner.data, sections["Mixing"][0], sections["Processing"][0])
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
        return self._current[0].mixing.root.child("InputChannel").count

    def value(self, channel: int, parameter: str, target: str = CHANNEL) -> str | int | float | bool:
        current = self._current[0]
        return _spec(target, parameter).decode(current.locate(target, channel, parameter).read(current.data))

    def channel(self, number: int, names: Iterable[str] = tuple(params.CHANNEL)) -> dict[str, Any]:
        return {"channel": number, **{p: self.value(number, p) for p in names}}

    def channels(self, names: Iterable[str] = params.SUMMARY) -> list[dict[str, Any]]:
        return [self.channel(n, names) for n in range(1, self.channel_count + 1)]

    def inputs(self) -> list[dict[str, Any]]:
        return [{"input": n, **{p: self.value(n, p, INPUT) for p in params.INPUT}} for n in range(1, 17)]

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
