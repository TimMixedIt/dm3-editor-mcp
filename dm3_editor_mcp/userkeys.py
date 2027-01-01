"""The six user defined keys. The Editor stores the assignment as up to three strings per key; the ones built here are
those DM3 Editor 3.1.0 wrote itself. A bus or channel is named by the same number as on a custom fader."""

from __future__ import annotations

from typing import Any

from .params import CUSTOM_NAMES, CUSTOM_SOURCES

FIELDS = ("function", "parameter1", "parameter2")
SCENE_ACTIONS = ("inc", "dec", "recall", "inc_recall", "dec_recall")
SEND_BUSES = ("fx_bus1", "fx_bus2", "mix1", "mix2", "mix3", "mix4", "mix5", "mix6", "matrix1", "matrix2")
CHANNELS = (*(f"ch{n}" for n in range(1, 17)), "stereo_input", "fx_return1", "fx_return2", *SEND_BUSES)
FUNCTIONS = ("none", "tap_tempo", "mute_group", "sends_on_fader", "ch_on", "cue", "scene", "bookmark")


def encode(function: str, target: str | int | None = None, with_cue: bool = False) -> tuple[str, str, str]:
    if function not in FUNCTIONS:
        raise ValueError(f"function must be one of {', '.join(FUNCTIONS)}")
    if with_cue and function != "sends_on_fader":
        raise ValueError("with_cue belongs to sends_on_fader")
    if function in ("none", "tap_tempo", "bookmark"):
        if target is not None:
            raise ValueError(f"{function} takes no target")
        return {"none": ("", "", ""), "tap_tempo": ("TAP TEMPO", "", ""),
                "bookmark": ("PAGE CHANGE", "BOOKMARK", "")}[function]
    if function == "mute_group":
        if type(target) is not int or not 1 <= target <= 6:
            raise ValueError("mute_group needs a target 1-6")
        return "MUTE MASTER", f"GROUP {target}", ""
    allowed = {"sends_on_fader": SEND_BUSES, "scene": SCENE_ACTIONS}.get(function, CHANNELS)
    if target not in allowed:
        raise ValueError(f"target of {function} must be one of {', '.join(allowed)}")
    if function == "scene":
        return "SCENE", target.upper().replace("_", " "), ""
    if function == "sends_on_fader":
        return "SENDS ON FADER", str(CUSTOM_SOURCES[target]), "With Cue" if with_cue else "Normal"
    return {"ch_on": "CH ON", "cue": "CUE"}[function], "SPECIFIC CH", str(CUSTOM_SOURCES[target])


def decode(function: str, first: str, second: str) -> dict[str, Any]:
    """The assignment in the words of encode(); anything else comes back as stored."""
    stored = (function, first, second)
    candidates: list[dict[str, Any]] = [{"function": name} for name in ("none", "tap_tempo", "bookmark")]
    candidates += [{"function": "mute_group", "target": n} for n in range(1, 7)]
    candidates += [{"function": "scene", "target": action} for action in SCENE_ACTIONS]
    number = first if function == "SENDS ON FADER" else second
    name = CUSTOM_NAMES.get(int(number)) if number.isdigit() else None
    if name in SEND_BUSES:
        candidates += [{"function": "sends_on_fader", "target": name, "with_cue": cue} for cue in (False, True)]
    if name in CHANNELS:
        candidates += [{"function": kind, "target": name} for kind in ("ch_on", "cue")]
    for candidate in candidates:
        if encode(candidate["function"], candidate.get("target"), candidate.get("with_cue", False)) == stored:
            return candidate
    return {"function": "other", "stored": [part for part in stored if part]}
