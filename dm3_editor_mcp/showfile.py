"""Read and edit the current memory of a DM3 showfile. The source file is never modified."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from . import bus_setup as setup, channel_link as link, fx, params, scenes, userkeys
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
    return params._path(*entry.path[:-1]) + ((entry.path[-1], number - 1),)


def _sections(container: Container, budget: Budget) -> dict[str, Section]:
    found: dict[str, list[Section]] = {name: [] for name in SECTIONS}
    setup_sections: list[Section] = []  # Setup and ConsoleSetup are part of the current memory, not of a scene
    for record in container.records:
        if record.tag in MMS_TAGS:
            section = Section.parse(container, record, budget)
            found.get(section.function, setup_sections).append(section)
    extra = [section for section in setup_sections if section.function in ("Setup", "ConsoleSetup")]
    if any(len(matches) != 1 for matches in found.values()) or len({s.function for s in extra}) != len(extra):
        raise FormatError(f"Missing or ambiguous section, expected one each of {', '.join(SECTIONS)}")
    return {**{name: matches[0] for name, matches in found.items()}, **{s.function: s for s in extra}}


@dataclass(frozen=True, slots=True)
class _Current:
    record: Record
    data: bytes
    sections: dict[str, Section]

    def locate(self, target: str, number: int, parameter: str, *, writing: bool = False):
        return self.field(target, number, _spec(target, parameter), writing=writing)

    def field(self, target: str, number: int, spec: Spec, *, writing: bool = False):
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
                for target in ("omni_out", "dante_out", "usb_out")}

    def custom_faders(self) -> dict[str, Any]:
        """The strips of the custom fader banks and the master strip of every bank."""
        return {**{bank: [self.value(n, "source", bank) for n in range(1, 9)] for bank in ("custom1", "custom2")},
                "main": {name: self.value(1, name, "custom_main") for name in params.CUSTOM_MAIN}}

    def monitor(self) -> dict[str, dict[str, Any]]:
        """The cue settings and the monitor output with its sources."""
        result = {target: self.strip(target, 1) for target in ("cue", "monitor")}
        for entry in result.values():
            del entry["number"]
        del result["monitor"]["source_stereo_r"]
        return result

    def automixer(self) -> dict[str, Any]:
        """Group bypass and the channels that are in the automixer."""
        names = ("automix_on", "automix_group", "automix_weight")
        return {**{f"bypass_{g}": self.value(1, f"bypass_{g}", "automixer") for g in "ab"},
                "channels": [{"number": n, **{p: self.value(n, p) for p in names}}
                             for n in range(1, params.AUTOMIX_CHANNELS + 1) if self.value(n, "automix_on")]}

    def user_keys(self) -> list[dict[str, Any]]:
        return [{"key": n, **userkeys.decode(*(self.value(n, field, "user_key") for field in userkeys.FIELDS))}
                for n in range(1, 7)]

    def set_user_keys(self, keys: Iterable[tuple]) -> tuple[ShowFile, list[dict[str, Any]]]:
        """Assign (key, function, target, with_cue) entries, all or none."""
        changes = []
        for key, function, target, with_cue in keys:
            stored = userkeys.encode(function, target, with_cue)
            changes += [Change(key, field, value, "user_key") for field, value in zip(userkeys.FIELDS, stored)]
        before = self.user_keys()
        result, _ = self.edit(changes)
        return result, [{"target": "user_key", "channel": new["key"], "parameter": "function",
                         "before": old, "after": new} for old, new in zip(before, result.user_keys()) if old != new]

    def fx(self) -> list[dict[str, Any]]:
        return self.overview("fx", _target("fx").specs)

    def _stored(self, target: str, number: int, spec: Spec) -> str | int:
        current = self._current[0]
        return current.field(target, number, spec).read(current.data)

    def is_stereo(self, target: str, number: int) -> bool:
        """Whether this mix or matrix is half of a stereo pair."""
        return target in setup.SOURCES and self._stored(target, number, setup.RELATION_SPEC) != 0

    def bus_setup(self) -> dict[str, dict[str, Any]]:
        result = {}
        for name, (target, first) in setup.PAIRS.items():
            point = self._stored(target, first, setup.SEND_POINT)
            entry = {"stereo": self.is_stereo(target, first),
                     "pan_link": bool(self._stored(target, first, setup.PAN_LINK)),
                     "send_point": next((n for n, raw in setup.SEND_POINTS.items() if raw == point), f"raw {point}")}
            if target == "mix" and self._stored(target, first, setup.BUS_TYPE) == "FIXED":
                entry["send_point"] = "fixed"
            result[name] = entry
        return result

    def set_bus_setup(self, pair: str, stereo: bool | None = None,
                      send_point: str | None = None,
                      pan_link: bool | None = None) -> tuple[ShowFile, list[dict[str, Any]]]:
        """Stereo or mono, pre_fader, pre_eq or (mixes only) fixed, and pan link, with everything the Editor changes
        along. Pairing copies the left bus and the sends to it over to the right one; pan link lets the send pans of
        the input channels follow their channel pan."""
        if pair not in setup.PAIRS:
            raise ValueError(f"pair must be one of {', '.join(setup.PAIRS)}")
        target, first = setup.PAIRS[pair]
        both = (first, first + 1)
        choices = (*setup.SEND_POINTS, "fixed") if target == "mix" else tuple(setup.SEND_POINTS)
        if send_point is not None and send_point not in choices:
            raise ValueError(f"send_point of {pair} must be one of {', '.join(choices)}")
        if stereo is not None and not isinstance(stereo, bool):
            raise ValueError("stereo is true or false")
        if pan_link is not None and not isinstance(pan_link, bool):
            raise ValueError("pan_link is true or false")
        before = self.bus_setup()[pair]
        if pan_link and not (before["stereo"] if stereo is None else stereo):
            raise ValueError(f"pan_link needs {pair} to be stereo")
        writes: dict[tuple[str, int, Spec], str | int] = {}

        def put(where: str, number: int, spec: Spec, raw: str | int) -> None:
            writes[where, number, spec] = raw

        def senders():
            for source in setup.SOURCES[target]:
                for number in range(1, _target(source).count + 1):
                    yield source, number

        def send(number: int, key: str) -> Spec:
            return _spec(source_kind, f"send_{target}{number}_{key}")

        def now(where: str, number: int, spec: Spec) -> str | int:
            return writes.get((where, number, spec), self._stored(where, number, spec))

        if send_point is not None and send_point != before["send_point"]:
            fixed, was_fixed = send_point == "fixed", before["send_point"] == "fixed"
            for number in both:
                if not fixed:
                    put(target, number, setup.SEND_POINT, setup.SEND_POINTS[send_point])
                if target == "mix" and fixed != was_fixed:
                    put(target, number, setup.BUS_TYPE, "FIXED" if fixed else "VARI")
            if fixed != was_fixed:
                level = 0 if fixed else params.FADER_OFF
                for source_kind, source in senders():
                    for number in both:
                        put(source_kind, source, send(number, "level"), level)
                        put(source_kind, source, send(number, "on"), int(not fixed))
                        put(source_kind, source, send(number, "pre"), int(not fixed))

        if stereo is not None and stereo != before["stereo"]:
            for number, relation in zip(both, setup.RELATION):
                put(target, number, setup.RELATION_SPEC, relation if stereo else 0)
                if target == "mix":
                    put(target, number, setup.GEQ_LINK, int(stereo))
                if not stereo:
                    put(target, number, setup.PAN_LINK, 0)
            if stereo:
                for name, spec in _target(target).specs.items():
                    if name in setup.OWN:
                        continue
                    if name == "pan":
                        for number in both:
                            put(target, number, spec, 0)
                    else:
                        put(target, first + 1, spec, now(target, first, spec))
                left = _spec("monitor", f"source_{target}{first}")  # the monitor source follows the left bus
                put("monitor", 1, _spec("monitor", f"source_{target}{first + 1}"), now("monitor", 1, left))
            for source_kind, source in senders():
                pan = f"send_{target}{first}_pan" in _target(source_kind).specs
                if stereo:
                    for key in ("level", "on", "pre"):
                        put(source_kind, source, send(first + 1, key), now(source_kind, source, send(first, key)))
                if pan:
                    hard = stereo and source_kind in setup.STEREO_SOURCES
                    value = (-63 if source % 2 else 63) if hard else 0
                    if stereo or source_kind in setup.STEREO_SOURCES:
                        for number in both:
                            put(source_kind, source, send(number, "pan"), value)

        if pan_link is not None and pan_link != before["pan_link"]:
            for number in both:
                put(target, number, setup.PAN_LINK, int(pan_link))
            if pan_link:
                pan_spec = _spec(CHANNEL, "pan")
                for channel in range(1, self.channel_count + 1):
                    for number in both:
                        put(CHANNEL, channel, _spec(CHANNEL, f"send_{target}{number}_pan"),
                            self._stored(CHANNEL, channel, pan_spec))

        changed = {key: raw for key, raw in writes.items() if self._stored(*key) != raw}
        if not changed:
            return self, []
        replacements: dict[Record, bytes] = {}
        for current in self._current:
            buffer = bytearray(current.data)
            for (where, number, spec), raw in changed.items():
                current.field(where, number, spec, writing=True).write(buffer, raw)
            replacements[current.record] = bytes(buffer)
        result = ShowFile(self._outer.replace_entries(replacements))
        after = result.bus_setup()[pair]
        differences = [{"target": "bus_setup", "channel": pair, "parameter": key, "before": before[key],
                        "after": after[key]} for key in after if after[key] != before[key]]
        return result, differences

    def scenes(self) -> list[dict[str, Any]]:
        """The user scenes (bank B)."""
        return scenes.listing(self._outer.data)

    def store_scene(self, number: int, title: str, comment: str = "",
                    overwrite: bool = False) -> tuple[ShowFile, dict[str, Any]]:
        """Store the current memory as scene B<number>, like the Editor's Store."""
        before = {s["number"]: s["title"] for s in self.scenes()}.get(number)
        result = ShowFile(scenes.store(self._outer.data, self._current[0].data, number, title, comment, overwrite))
        return result, {"target": "scene", "channel": number, "parameter": "title", "before": before, "after": title}

    def channel_links(self) -> list[list[int]]:
        """The linked input channels, group by group."""
        groups: dict[int, list[int]] = {}
        for channel in range(1, self.channel_count + 1):
            group = self._stored(CHANNEL, channel, link.GROUP)
            if group:
                groups.setdefault(group, []).append(channel)
        return [groups[group] for group in sorted(groups)]

    def set_channel_link(self, channels: list[int], linked: bool = True) -> tuple[ShowFile, list[dict[str, Any]]]:
        """Link input channels (the first one's processing is copied to the others), or unlink the groups of the
        given channels."""
        for channel in channels:
            _element(CHANNEL, channel)
        if len(set(channels)) != len(channels) or len(channels) < (2 if linked else 1):
            raise ValueError("Name each channel once; linking needs at least two")
        groups = self.channel_links()
        writes: dict[tuple[int, Spec], str | int] = {}
        if linked:
            taken = [c for group in groups for c in group if c in channels]
            if taken:
                raise ValueError(f"Channels {taken} are already linked; unlink them first")
            used = {self._stored(CHANNEL, group[0], link.GROUP) for group in groups}
            group_id = next(n for n in range(1, self.channel_count + 1) if n not in used)
            for channel in channels:
                writes[channel, link.GROUP] = group_id
                for name, spec in _target(CHANNEL).specs.items():
                    if link.is_linked(name):
                        writes[channel, spec] = self._stored(CHANNEL, channels[0], spec)
        else:
            for group in groups:
                if set(group) & set(channels):
                    writes.update({(channel, link.GROUP): 0 for channel in group})
        replacements: dict[Record, bytes] = {}
        for current in self._current:
            buffer = bytearray(current.data)
            for (channel, spec), raw in writes.items():
                if current.field(CHANNEL, channel, spec).read(current.data) != raw:
                    current.field(CHANNEL, channel, spec, writing=True).write(buffer, raw)
            replacements[current.record] = bytes(buffer)
        data = self._outer.replace_entries(replacements)
        if data == self._outer.data:
            return self, []
        result = ShowFile(data)
        return result, [{"target": "channel_link", "channel": list(channels), "parameter": "linked",
                         "before": groups, "after": result.channel_links()}]

    def _mirrored(self, changes: list[Change]) -> list[Change]:
        """The Editor keeps linked input channels, both buses of a stereo pair and the sends to them equal, and with
        pan link the send pans of an input channel follow its pan."""
        changes = list(changes)
        wanted = {(c.target, c.channel, c.parameter): c for c in changes}
        groups = self.channel_links()
        for change in list(changes):
            if change.target != CHANNEL or not link.is_linked(change.parameter):
                continue
            for channel in next((g for g in groups if change.channel in g), ()):
                key = (CHANNEL, channel, change.parameter)
                if key not in wanted:
                    wanted[key] = Change(channel, change.parameter, change.value)
                    changes.append(wanted[key])
                elif wanted[key].value != change.value:
                    raise ValueError(f"{change.parameter} of linked channels must be equal")
        linked = [name for target, first in setup.PAIRS.values()
                  if self._stored(target, first, setup.PAN_LINK)
                  for name in (f"send_{target}{first}_pan", f"send_{target}{first + 1}_pan")]
        for change in list(changes):
            if change.target != CHANNEL:
                continue
            _element(CHANNEL, change.channel)
            if change.parameter == "pan":
                for name in linked:
                    other = wanted.get((CHANNEL, change.channel, name))
                    if other is None:
                        wanted[CHANNEL, change.channel, name] = Change(change.channel, name, change.value)
                        changes.append(wanted[CHANNEL, change.channel, name])
                    elif other.value != change.value:
                        raise ValueError(f"{name} follows the channel pan while pan link is on")
            elif change.parameter in linked:
                pan = wanted.get((CHANNEL, change.channel, "pan"))
                if change.value != (pan.value if pan else self.value(change.channel, "pan")):
                    raise ValueError(f"{change.parameter} follows the channel pan while pan link is on")
        extra = []
        for change in changes:
            if change.parameter not in params.TARGETS.get(change.target, params.TARGETS["fx"]).specs:
                continue
            target, number, parameter = change.target, change.channel, change.parameter
            _element(target, number)
            if target == "monitor":  # both sides of the stereo bus and of a stereo pair are one button
                source = parameter.removeprefix("source_")
                bus = source.rstrip("0123456789")
                if source.startswith("stereo"):
                    other_name = "source_stereo" if source == "stereo_r" else "source_stereo_r"
                elif bus in ("mix", "matrix") and self.is_stereo(bus, int(source.removeprefix(bus))):
                    index = int(source.removeprefix(bus))
                    other_name = f"source_{bus}{index + 1 if index % 2 else index - 1}"
                else:
                    continue
                twin = (target, number, other_name)
            elif parameter.startswith(("send_mix", "send_matrix")):
                _, name, key = parameter.split("_")  # send_<mix|matrix><n>_<level|on|pre|pan>
                bus = name.rstrip("0123456789")
                index = int(name.removeprefix(bus))
                if not self.is_stereo(bus, index):
                    continue
                twin = (target, number, f"send_{bus}{index + 1 if index % 2 else index - 1}_{key}")
            elif target == "stereo" and parameter not in ("name", "color", "icon", "insert_return"):  # L and R are one strip
                twin = (target, 3 - number, parameter)
            elif parameter not in setup.OWN and self.is_stereo(target, number):
                twin = (target, number + 1 if number % 2 else number - 1, parameter)
            else:
                continue
            other = wanted.get(twin)
            if other is None:
                wanted[twin] = Change(twin[1], twin[2], change.value, twin[0])
                extra.append(wanted[twin])
            elif other.value != change.value:
                raise ValueError(f"{parameter} of {target} {number} and its stereo partner must be equal")
        return changes + extra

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
        changes = self._mirrored(changes)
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
            if (change.target == CHANNEL and change.parameter.startswith("automix_")
                    and change.channel > params.AUTOMIX_CHANNELS):
                raise ValueError(f"The automixer only has channels 1-{params.AUTOMIX_CHANNELS}")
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
        for target, number in {(d["target"], d["channel"]) for d in differences if d["parameter"].startswith("geq_")}:
            used = sum(result.value(number, f"geq_{band}", target) != 0 for band in params.GEQ_BANDS)
            if used > params.GEQ_LIMIT:
                raise ValueError(f"{target} {number}: the graphic EQ allows {params.GEQ_LIMIT} bands away from 0 dB, "
                                 f"not {used}")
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
