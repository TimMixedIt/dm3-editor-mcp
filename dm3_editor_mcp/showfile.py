"""Read and edit the current memory of a DM3 showfile. The source file is never modified."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from .mbdf import Budget, Container, FILE_TAG, FormatError, MAX_PROJECT_SIZE, MMS_TAGS, Record, Section

CURRENT_NAMES = ("CurrentBackupFile.bup", "CurrentBackupFile.bup.old")
FADER_OFF = -32768
FADER_RANGE = (-13800, 1000)  # 0.01 dB
# Strings as found in the factory files of DM3 Editor 3.1.0.
COLORS = ("Blue", "Orange", "Yellow", "Purple", "SkyBlue", "Pink", "Red", "Green", "Off")
ICONS = ("Blank", "DynamicMic")  # extended as soon as more values are verified in the Editor
ANALOG_IN = 0x01400000  # rear input n (1-16) = ANALOG_IN + n - 1
UNPATCHED = 0

# parameter -> (collection, field, (kind, width))
FIELDS = {
    "name": ("Label", "Name", (0, 64)),
    "color": ("Label", "Color", (0, 8)),
    "icon": ("Label", "Icon", (0, 12)),
    "fader": ("Fader", "Level", (1, 2)),
    "on": ("Fader", "On", (2, 1)),
    "input_patch": ("Patch", "Source", (2, 4)),
}


@dataclass(frozen=True, slots=True)
class Change:
    """One setting of one input channel (1-16). input_patch: rear input 1-16, or 0 for unpatched."""

    channel: int
    parameter: str
    value: str | int | bool


def _encode(parameter: str, value: Any) -> str | int:
    if parameter not in FIELDS:
        raise ValueError(f"Unknown parameter {parameter!r}; one of {', '.join(FIELDS)}")
    if parameter == "name":
        if not isinstance(value, str) or len(value) > 64 or not value.isascii() or not value.isprintable():
            raise ValueError("A name is up to 64 printable ASCII characters")
        return value
    if parameter in ("color", "icon"):
        choices = COLORS if parameter == "color" else ICONS
        if value not in choices:
            raise ValueError(f"{parameter} must be one of {', '.join(choices)}")
        return value
    if parameter == "on":
        if not isinstance(value, bool):
            raise ValueError("on is true or false")
        return int(value)
    if type(value) is not int:
        raise ValueError(f"{parameter} is a whole number")
    if parameter == "fader":
        if value != FADER_OFF and not FADER_RANGE[0] <= value <= FADER_RANGE[1]:
            raise ValueError(f"fader is in 0.01 dB: {FADER_RANGE[0]}..{FADER_RANGE[1]}, or {FADER_OFF} for off")
        return value
    if not 0 <= value <= 16:
        raise ValueError("input_patch is a rear input 1-16, or 0 for unpatched")
    return ANALOG_IN + value - 1 if value else UNPATCHED


def _decode(parameter: str, raw: str | int) -> str | int | bool:
    if parameter == "on":
        return bool(raw)
    if parameter == "input_patch":
        if raw == UNPATCHED:
            return 0
        if ANALOG_IN <= raw < ANALOG_IN + 16:
            return int(raw) - ANALOG_IN + 1
        return f"raw {int(raw):#x}"
    return raw


@dataclass(frozen=True, slots=True)
class _Current:
    record: Record
    data: bytes
    mixing: Section

    def locate(self, channel: int, parameter: str, *, writing: bool = False):
        collection, field, shape = FIELDS[parameter]
        count = self.mixing.root.child("InputChannel").count
        if type(channel) is not int or not 1 <= channel <= count:
            raise ValueError(f"Input channel must be between 1 and {count}")
        path = (("InputChannel", channel - 1), (collection, 0))
        return self.mixing.locate(path, field, shape, disjoint=writing)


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
            sections = [Section.parse(inner, r, budget) for r in inner.records
                        if r.tag in MMS_TAGS and r.name == "Mixing"]
            if len(sections) != 1:
                raise FormatError("Missing or ambiguous Mixing section")
            found[record.name] = _Current(record, inner.data, sections[0])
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

    def value(self, channel: int, parameter: str) -> str | int | bool:
        current = self._current[0]
        return _decode(parameter, current.locate(channel, parameter).read(current.data))

    def channels(self) -> list[dict[str, Any]]:
        return [{"channel": n, **{p: self.value(n, p) for p in FIELDS}} for n in range(1, self.channel_count + 1)]

    def edit(self, changes: Iterable[Change]) -> tuple[ShowFile, list[dict[str, Any]]]:
        """Apply a whole batch or nothing. Returns the new snapshot and the list of differences."""
        replacements: dict[Record, bytearray] = {}
        differences: list[dict[str, Any]] = []
        seen: set[tuple[int, str]] = set()
        for change in changes:
            key = (change.channel, change.parameter)
            if key in seen:
                raise ValueError(f"Repeated setting {change.parameter} for input {change.channel}")
            seen.add(key)
            new = _encode(change.parameter, change.value)
            before = self.value(change.channel, change.parameter)
            after = _decode(change.parameter, new)
            if before == after:
                continue
            for current in self._current:  # the .old copy gets the same value, as the Editor writes both
                buffer = replacements.setdefault(current.record, bytearray(current.data))
                current.locate(change.channel, change.parameter, writing=True).write(buffer, new)
            differences.append({"channel": change.channel, "parameter": change.parameter,
                                "before": before, "after": after})
        if not differences:
            return self, []
        data = self._outer.replace_entries({record: bytes(buffer) for record, buffer in replacements.items()})
        result = ShowFile(data)
        for item in differences:
            if result.value(item["channel"], item["parameter"]) != item["after"]:
                raise FormatError(f"Re-read did not verify CH {item['channel']} {item['parameter']}")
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
