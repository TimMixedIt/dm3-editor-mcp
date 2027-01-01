"""Local stdio MCP server for offline DM3 show files. One open show; nothing is written until save_show_as."""

from __future__ import annotations

import functools
from pathlib import Path
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, ConfigDict, StrictBool, StrictFloat, StrictInt, StrictStr

from . import fx, params
from .showfile import CHANNEL, INPUT, Change, ShowFile

server = MCPServer("dm3-editor", instructions=(
    "Offline editing of Yamaha DM3 show files (.dm3f). open_show, change, then save_show_as to a NEW file; the source "
    "is never modified. Before building a show from an input list, read get_build_guide: it has the order of steps "
    "(bus setup first), the questions to ask and a complete example. Ask instead of guessing, and tell the user that "
    "values set offline are starting points."))
GUIDES = {path.stem: path for path in sorted((Path(__file__).parent / "knowledge").iterdir())}
_state: dict[str, Any] = {}


class ChannelChange(BaseModel):
    """One channel setting. dB, Hz and ms as numbers; fader also "off"; input_patch = rear input 1-16 (0 = unpatched)
    or "dante1".."dante16", "usb1".."usb18", "pb_l", "pb_r", "fx1_l", "fx1_r", "fx2_l", "fx2_r";
    pan -63..63; switches true|false. Automixer (channels 1-8 only): automix_on, automix_group a|b,
    automix_weight -100..15 dB. get_parameters lists all names with their ranges."""

    model_config = ConfigDict(extra="forbid")
    channel: StrictInt
    parameter: StrictStr
    value: StrictStr | StrictBool | StrictInt | StrictFloat


class BusChange(BaseModel):
    """One setting of a bus, return or effect unit. target: stereo_input 1-2, fx_return 1-4, mix 1-6, matrix 1-2,
    stereo 1-2 (L, R), fx_bus 1-2, fx 1-2. get_parameters lists the names per target.
    target "automixer" (number 1): bypass_a, bypass_b switch a whole automixer group out.
    input_patch (stereo_input, fx_return) takes the same values as on a channel.
    For fx also: parameter "type" (the effect, resets its settings to the defaults) and the settings of that type,
    listed by get_parameters under fx_types. Times in s or ms, frequencies in Hz (filters also "thru"), note values
    like "1/8." (dotted eighth)."""

    model_config = ConfigDict(extra="forbid")
    target: Literal["stereo_input", "fx_return", "mix", "matrix", "stereo", "fx_bus", "fx", "automixer"]
    number: StrictInt
    parameter: StrictStr
    value: StrictStr | StrictBool | StrictInt | StrictFloat


class InputChange(BaseModel):
    """Head amp of one rear input 1-16: gain 0..64 dB in whole dB, phantom (+48V) true|false."""

    model_config = ConfigDict(extra="forbid")
    input: StrictInt
    parameter: StrictStr
    value: StrictBool | StrictInt | StrictFloat


class OutputChange(BaseModel):
    """What one output port carries. output: omni 1-8 (rear XLR), dante 1-16 or usb 1-18. source: none, mix1..mix6, stereo_l,
    stereo_r, matrix1, matrix2, monitor_l, monitor_r, cue_l, cue_r, osc, insert_ch1..16, insert_mix1..6,
    insert_stereo_l/r, insert_matrix1..2."""

    model_config = ConfigDict(extra="forbid")
    output: Literal["omni", "dante", "usb"]
    number: StrictInt
    source: StrictStr


class CustomFaderChange(BaseModel):
    """One strip of a custom fader bank. bank custom1/custom2 with strip 1-8, or strip "main" for the master strip of
    custom1, custom2, mixer or remote. source: none, ch1..ch16, stereo_input, fx_return1/2, mix1..mix6, stereo,
    matrix1/2, fx_bus1/2, monitor, and for a master strip also "main"."""

    model_config = ConfigDict(extra="forbid")
    bank: Literal["custom1", "custom2", "mixer", "remote"]
    strip: StrictInt | Literal["main"]
    source: StrictStr


class UserKeyChange(BaseModel):
    """One user defined key 1-6. function and its target: none, tap_tempo, bookmark (no target); mute_group (1-6);
    sends_on_fader (fx_bus1/2, mix1..6, matrix1/2; with_cue optional); ch_on and cue (ch1..ch16, stereo_input,
    fx_return1/2, fx_bus1/2, mix1..6, matrix1/2); scene (inc, dec, recall, inc_recall, dec_recall)."""

    model_config = ConfigDict(extra="forbid")
    key: StrictInt
    function: StrictStr
    target: StrictInt | StrictStr | None = None
    with_cue: StrictBool = False


class MonitorChange(BaseModel):
    """One setting. section "cue": mode (mix_cue|last_cue), input_point (pfl|post_pan), output_point (pfl|afl),
    input_trim and output_trim (-30..20 dB). section "monitor": on, level (dB or "off"), mono, cue_interruption,
    delay_on, delay_ms, and the switches source_stereo, source_mix1..6, source_matrix1/2, source_playback,
    source_usb (USB 17/18)."""

    model_config = ConfigDict(extra="forbid")
    section: Literal["cue", "monitor"]
    parameter: StrictStr
    value: StrictStr | StrictBool | StrictInt | StrictFloat


class BusPairChange(BaseModel):
    """Bus setup of one pair. stereo true|false; send_point of the sends into it: pre_fader, pre_eq or fixed
    (mixes only); pan_link true|false (stereo pairs only). Leave out what should stay."""

    model_config = ConfigDict(extra="forbid")
    pair: Literal["mix1_2", "mix3_4", "mix5_6", "matrix1_2"]
    stereo: StrictBool | None = None
    send_point: Literal["pre_fader", "pre_eq", "fixed"] | None = None
    pan_link: StrictBool | None = None


def _tool(function):
    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except (ValueError, OSError) as error:  # FormatError is a ValueError
            raise ToolError(str(error)) from error

    return server.tool()(wrapper)


def _show() -> ShowFile:
    if "show" not in _state:
        raise ToolError("No show is open; call open_show first")
    return _state["show"]


@_tool
def get_build_guide(topic: str = "") -> dict[str, Any]:
    """How to build a show from an input list (German). Without topic: the topic list. Read anleitung first;
    fragenkatalog are the questions to ask, startwerte the processing per source, band-beispiel a complete show as a
    list of tool calls."""
    if not topic:
        return {"topics": list(GUIDES)}
    if topic not in GUIDES:
        raise ValueError(f"Unknown topic {topic!r}. Topics: {', '.join(GUIDES)}")
    return {"topic": topic, "text": GUIDES[topic].read_text(encoding="utf-8")}


@server.prompt(title="DM3-Show aus Input-Liste bauen")
def build_show(input_liste: str) -> str:
    """Start building a show from an input list."""
    return (f"Baue eine DM3-Show aus dieser Input-Liste:\n\n{input_liste}\n\n"
            "Lies zuerst get_build_guide mit den Themen anleitung, fragenkatalog und startwerte und halte dich daran.")


@_tool
def open_show(path: str) -> dict[str, Any]:
    """Open a .dm3f show file saved by DM3 Editor. The file itself is never changed."""
    _state.update(show=ShowFile.open(path), source=path, changes=[])
    return {"path": path, "channels": _state["show"].channels(), "inputs": _state["show"].inputs()}


@_tool
def get_parameters() -> dict[str, Any]:
    """All settable channel and input parameters with units, ranges, colors and icons."""
    def describe(spec: params.Spec) -> dict[str, Any]:
        if spec.kind == "source":
            return {"type": "choice", "choices": list(params.SOURCES)}
        if spec.kind == "return":
            return {"type": "choice", "choices": list(params.RETURNS)}
        if spec.kind in ("custom", "custom_main"):
            table = params.MAIN_SOURCES if spec.kind == "custom_main" else params.CUSTOM_SOURCES
            return {"type": "choice", "choices": list(table)}
        if spec.kind in ("point", "enum"):
            return {"type": "choice", "choices": list(spec.choices)}
        if spec.kind not in ("number", "fader"):
            return {"type": spec.kind}
        return {"type": spec.kind, "min": spec.low / spec.scale, "max": spec.high / spec.scale,
                "step": spec.step / spec.scale, "unit": spec.unit}

    return {"targets": {target: {n: describe(s) for n, s in entry.specs.items()}
                        for target, entry in params.TARGETS.items() if target != "user_key"},
            "counts": {target: entry.count for target, entry in params.TARGETS.items()},
            "fx_types": {kind: {n: p.describe() for n, p in fx.PARAMETERS.get(kind, {}).items()}
                         for kind in fx.DEFAULTS},
            "colors": list(params.COLORS), "icons": list(params.ICONS)}


@_tool
def get_channels(channel: int | None = None) -> dict[str, Any]:
    """Without a channel: overview of all 16 channels and head amps. With a channel: all its settings."""
    if channel is not None:
        return _show().channel(channel)
    return {"channels": _show().channels(), "inputs": _show().inputs()}


@_tool
def get_buses(target: str | None = None, number: int | None = None) -> dict[str, Any]:
    """Without arguments: names and faders of all buses and returns plus the two effect units. With target and number:
    all settings of that one. Without arguments also the output patch, the bus setup, the channel links, the custom fader banks,
    the user defined keys, the automixer, cue and monitor."""
    if target is not None and number is not None:
        return _show().strip(target, number)
    return {**_show().buses(), "fx": _show().fx(), "outputs": _show().outputs(),
            "bus_setup": _show().bus_setup(),
            "channel_links": _show().channel_links(),
            "custom_faders": _show().custom_faders(),
            "user_keys": _show().user_keys(),
            "automixer": _show().automixer(),
            **_show().monitor()}


def _stage(changes: list[Change], preview: bool) -> dict[str, Any]:
    show, differences = _show().edit(changes)
    if not preview:
        _state["show"] = show
        _state["changes"] += differences
    return {"preview": preview, "differences": differences}


@_tool
def set_channels(changes: list[ChannelChange], preview: bool = False) -> dict[str, Any]:
    """Stage a batch of channel settings (names, colors, fader, EQ, gate, compressor ...). Invalid batches change nothing."""
    return _stage([Change(c.channel, c.parameter, c.value) for c in changes], preview)


@_tool
def set_inputs(changes: list[InputChange], preview: bool = False) -> dict[str, Any]:
    """Stage head amp gain and +48V of rear inputs. Only switch +48V on where the source needs phantom power."""
    return _stage([Change(c.input, c.parameter, c.value, INPUT) for c in changes], preview)


@_tool
def set_buses(changes: list[BusChange], preview: bool = False) -> dict[str, Any]:
    """Stage settings of mixes, matrices, stereo bus, returns and effect units. Invalid batches change nothing."""
    return _stage([Change(c.number, c.parameter, c.value, c.target) for c in changes], preview)


@_tool
def set_outputs(changes: list[OutputChange], preview: bool = False) -> dict[str, Any]:
    """Stage the output patch: which bus or signal leaves at which Omni, Dante or USB output.
    The send of an insert is such a source (insert_ch1 ...); its return is the parameter insert_return."""
    return _stage([Change(c.number, "source", c.source, f"{c.output}_out") for c in changes], preview)


@_tool
def set_custom_faders(changes: list[CustomFaderChange], preview: bool = False) -> dict[str, Any]:
    """Stage what lies on the custom fader banks (the CUSTOM fader bank keys of console and Editor)."""
    staged = []
    for c in changes:
        if c.strip == "main":
            staged.append(Change(1, c.bank, c.source, "custom_main"))
        elif c.bank in ("custom1", "custom2"):
            staged.append(Change(c.strip, "source", c.source, c.bank))
        else:
            raise ValueError(f"The {c.bank} bank only has a main strip")
    return _stage(staged, preview)


@_tool
def set_user_keys(changes: list[UserKeyChange], preview: bool = False) -> dict[str, Any]:
    """Stage the assignment of the user defined keys."""
    show, differences = _show().set_user_keys([(c.key, c.function, c.target, c.with_cue) for c in changes])
    if not preview:
        _state["show"] = show
        _state["changes"] += differences
    return {"preview": preview, "differences": differences}


@_tool
def set_monitor(changes: list[MonitorChange], preview: bool = False) -> dict[str, Any]:
    """Stage cue and monitor settings. They belong to the console setup and are not part of scenes."""
    return _stage([Change(1, c.parameter, c.value, c.section) for c in changes], preview)


@_tool
def set_bus_setup(changes: list[BusPairChange], preview: bool = False) -> dict[str, Any]:
    """Stage the bus setup (stereo pairs, send point, fixed, pan link). Do this before setting names, levels and sends: pairing
    copies the left bus and its sends to the right one, and fixed or back to pre fader/EQ resets the send levels."""
    show, differences = _show(), []
    for change in changes:
        show, found = show.set_bus_setup(change.pair, change.stereo, change.send_point, change.pan_link)
        differences += found
    if not preview:
        _state["show"] = show
        _state["changes"] += differences
    return {"preview": preview, "differences": differences}


@_tool
def set_channel_link(channels: list[StrictInt], linked: bool = True, preview: bool = False) -> dict[str, Any]:
    """Link input channels (Ch Link), e.g. a stereo source: processing, on and send on/pre of the first channel are
    copied to the others and later changes of these apply to the whole group. Faders, pans, send levels, names and
    head amps stay per channel. linked=false unlinks the groups of the given channels."""
    show, differences = _show().set_channel_link(channels, linked)
    if not preview:
        _state["show"] = show
        _state["changes"] += differences
    return {"preview": preview, "differences": differences}


@_tool
def get_scenes() -> list[dict[str, Any]]:
    """The user scenes of bank B (number 0 = B00). Bank A holds the factory scenes."""
    return _show().scenes()


@_tool
def store_scene(number: int, title: str, comment: str = "", overwrite: bool = False) -> dict[str, Any]:
    """Store the settings as they are now as scene B<number> (0-99). For several scenes: set, store, change, store the
    next. An existing scene is only replaced with overwrite=true. The current settings stay as they are."""
    show, difference = _show().store_scene(number, title, comment, overwrite)
    _state["show"] = show
    _state["changes"].append(difference)
    return {"differences": [difference], "scenes": show.scenes()}


@_tool
def copy_fx(source: str, source_unit: int, unit: int) -> dict[str, Any]:
    """Give FX 1 or 2 the effect type and settings of FX source_unit in another DM3 file (.dm3f or .dm3s), for
    example a show of the user or a factory scene inside the DM3 Editor app."""
    show, difference = _show().copy_fx(source, source_unit, unit)
    _state["show"] = show
    _state["changes"].append(difference)
    return {"differences": [difference]}


@_tool
def save_show_as(path: str) -> dict[str, Any]:
    """Write the show with all staged changes to a new .dm3f plus <path>.audit.json. Never overwrites."""
    audit = {"source": _state.get("source"), "changes": _state.get("changes", [])}
    return {"saved": str(_show().save_as(path, audit)), "changes": len(audit["changes"])}


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()
