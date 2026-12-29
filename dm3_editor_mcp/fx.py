"""DM3 effect types and the meaning of their stored values (FX/Param/Bank/Value[64]).

The defaults are what DM3 Editor 3.1.0 stores right after a type is selected. Parameter positions and value tables
were found by writing distinct values into a show and reading them off the Editor. Ranges are what the Editor's
controls reach; where they differ from the DM3 reference manual, the Editor wins. With sync on, the Editor only
recalculates times and frequencies when note or tempo are changed there."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

DEFAULTS: dict[str, tuple[int, ...]] = {
    "RevHDHall": (19, 3, 32, 55, 8, 35, 117),
    "RevHDRoom": (9, 3, 3, 50, 5, 19, 99),
    "RevHDPlate": (21, 0, 13, 47, 7, 16, 96),
    "R3Hall": (15, 25, 7, 7, 3, 24, 94, 1, 55),
    "R3Room": (13, 2, 4, 7, 1, 34, 106, 2, 48),
    "R3Plate": (17, 12, 9, 6, 2, 36, 106, 0, 126),
    "EarlyRef": (5, 44, 9, 7, 7, 3, 8, 10, 26, 99),
    "GateReverb": (0, 9, 8, 0, 7, 1, 0, 4, 19, 108),
    "MonoDelay": (5000, 20, 6, 35, 105, 1, 9, 500),
    "StereoDelay": (2700, 3750, 40, 25, 5, 0, 115, 1, 6, 8, 500),
    "DelayLCR": (1890, 3780, 2520, 3770, 11, 4, 31, 102, 50, 95, 50, 1, 6, 9, 7, 9, 378),
    "Echo": (1790, 1193, 1790, 1790, 30, -30, 25, 7, 7, 111, 1, 6, 4, 6, 6, 358),
    "PingPongDelay": (5000, 14, 4, 0, 115, 1, 9, 500),
    "Chorus": (14, 30, 60, 70, 0, 9, 500),
    "Flange": (6, 62, 75, -70, 0, 9, 500),
    "Symphonic": (16, 70, 50, 0, 9, 500),
    "Phaser": (19, 30, 55, 9, 16, 117, 0, 9, 500),
    "DualPitch": (0, 0, 6, -5, 100, 100, 0, 126, 1, 2, 0, 0, 0, 6, 6, 500),
}
SIZE = 64


def _r40(index: int) -> float:
    """HPF/LPF frequencies: 40 steps per decade, index 0 = 20 Hz."""
    series = (1.0, 1.06, 1.12, 1.18, 1.25, 1.32, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 2.0, 2.12, 2.24, 2.36, 2.5, 2.65,
              2.8, 3.0, 3.15, 3.35, 3.55, 3.75, 4.0, 4.25, 4.5, 4.75, 5.0, 5.3, 5.6, 6.0, 6.3, 6.7, 7.1, 7.5, 8.0,
              8.5, 9.0, 9.5)
    decade, step = divmod(index + 12, 40)
    return round(series[step] * 10 ** (decade + 1), 1)


def _r20(index: int) -> float:
    """High damp frequencies: 20 steps per decade, index 0 = 20 Hz."""
    series = (1.0, 1.1, 1.25, 1.4, 1.6, 1.8, 2.0, 2.2, 2.5, 2.8, 3.2, 3.6, 4.0, 4.5, 5.0, 5.6, 6.3, 7.0, 8.0, 9.0)
    decade, step = divmod(index + 6, 20)
    return round(series[step] * 10 ** (decade + 1), 1)


def _reverb_time(index: int) -> float:
    if index <= 47:
        return (index + 3) / 10
    if index <= 57:
        return 5 + (index - 47) / 2
    if index <= 67:
        return float(10 + index - 57)
    return {68: 25.0, 69: 30.0}[index]


# Modulation frequency in Hz by stored value 0..127
_LFO = (
    0.00, 0.04, 0.08, 0.13, 0.17, 0.21, 0.25, 0.29, 0.34, 0.38, 0.42, 0.46, 0.51, 0.55, 0.59, 0.63,
    0.67, 0.72, 0.76, 0.80, 0.84, 0.88, 0.93, 0.97, 1.01, 1.05, 1.09, 1.14, 1.18, 1.22, 1.26, 1.30,
    1.35, 1.39, 1.43, 1.47, 1.51, 1.56, 1.60, 1.64, 1.68, 1.72, 1.77, 1.81, 1.85, 1.89, 1.94, 1.98,
    2.02, 2.06, 2.10, 2.15, 2.19, 2.23, 2.27, 2.31, 2.36, 2.40, 2.44, 2.48, 2.52, 2.57, 2.61, 2.65,
    2.69, 2.78, 2.86, 2.94, 3.03, 3.11, 3.20, 3.28, 3.37, 3.45, 3.53, 3.62, 3.70, 3.87, 4.04, 4.21,
    4.37, 4.54, 4.71, 4.88, 5.05, 5.22, 5.38, 5.55, 5.72, 6.06, 6.39, 6.73, 7.07, 7.40, 7.74, 8.08,
    8.41, 8.75, 9.08, 9.42, 9.76, 10.1, 10.8, 11.4, 12.1, 12.8, 13.5, 14.1, 14.8, 15.5, 16.2, 16.8,
    17.5, 18.2, 19.5, 20.9, 22.2, 23.6, 24.9, 26.2, 27.6, 28.9, 30.3, 31.6, 33.0, 34.3, 37.0, 39.7)


def _mod_delay(index: int) -> float:
    if index <= 100:
        return index / 10
    if index <= 105:
        return round(10 + (index - 100) * 1.1, 1)
    return round(15.5 + (index - 105) * 34.5 / 22, 1)


# Note values by stored value; "none" is shown as ----, T = triplet, a dot = dotted, 2/1 = two whole notes
NOTES = ("none", "1/32T", "1/16T", "1/16", "1/8T", "1/16.", "1/8", "1/4T", "1/8.", "1/4", "1/4.", "1/2", "1/2.",
         "1/1", "2/1")

TABLES: dict[str, dict[int, float]] = {  # stored value -> value shown by the Editor
    "reverb_time": {i: _reverb_time(i) for i in range(70)},
    "initial_delay": {i: round(0.1 + i * 199.9 / 127, 1) for i in range(128)},
    "high_damp": {i: _r20(i) for i in range(34, 61)},
    "hpf": {i: _r40(i) for i in range(1, 105)},
    "lpf": {i: _r40(i) for i in range(16, 117)},
    "lfo_frequency": dict(enumerate(_LFO)),
    "mod_delay": {i: _mod_delay(i) for i in range(128)},
    "pitch_delay": {i: round(0.1 + i * 399.9 / 127, 1) for i in range(128)},
    "room_size": {i: round(0.1 + i * 19.9 / 127, 1) for i in range(128)},
}
THRU = {"hpf": 0, "lpf": 117}


@dataclass(frozen=True, slots=True)
class Param:
    index: int
    kind: str  # table | number | switch | choice
    low: float = 0
    high: float = 0
    table: str = ""
    scale: int = 1  # stored = value * scale + offset
    offset: int = 0
    unit: str = ""
    choices: tuple[str, ...] = ()  # stored = position + offset

    def describe(self) -> dict[str, Any]:
        if self.kind == "switch":
            return {"type": "switch"}
        if self.kind == "choice":
            return {"type": "choice", "choices": list(self.choices)}
        if self.kind == "table":
            values = TABLES[self.table].values()
            info = {"type": "number", "min": min(values), "max": max(values), "unit": self.unit,
                    "note": "snaps to the nearest step of the desk"}
            if self.table in THRU:
                info["also"] = "thru"
            return info
        return {"type": "number", "min": self.low, "max": self.high, "step": 1 / self.scale, "unit": self.unit}

    def encode(self, name: str, value: Any) -> int:
        if self.kind == "switch":
            if not isinstance(value, bool):
                raise ValueError(f"{name} is true or false")
            return int(value)
        if self.kind == "choice":
            if value not in self.choices:
                raise ValueError(f"{name} must be one of {', '.join(self.choices)}")
            return self.choices.index(value) + self.offset
        if self.kind == "table":
            table = TABLES[self.table]
            if value == "thru" and self.table in THRU:
                return THRU[self.table]
            low, high = min(table.values()), max(table.values())
            if type(value) not in (int, float) or not low <= value <= high:
                also = " or thru" if self.table in THRU else ""
                raise ValueError(f"{name} must be {low:g}..{high:g} {self.unit}{also}".strip())
            return min(table, key=lambda raw: abs(table[raw] - value))
        limits = f"{self.low:g}..{self.high:g} {self.unit}".strip()
        if type(value) not in (int, float) or not self.low <= value <= self.high:
            raise ValueError(f"{name} must be {limits}")
        scaled = value * self.scale
        if abs(scaled - round(scaled)) > 1e-6:
            raise ValueError(f"{name} must be {limits} in steps of {1 / self.scale:g}")
        return round(scaled) + self.offset

    def decode(self, raw: int) -> Any:
        if self.kind == "switch":
            return bool(raw)
        if self.kind == "choice":
            position = raw - self.offset
            return self.choices[position] if 0 <= position < len(self.choices) else f"raw {raw}"
        if self.kind == "table":
            if THRU.get(self.table) == raw:
                return "thru"
            return TABLES[self.table].get(raw, f"raw {raw}")
        value = (raw - self.offset) / self.scale
        return int(value) if self.scale == 1 else value


def _table(index: int, table: str, unit: str) -> Param:
    return Param(index, "table", table=table, unit=unit)


def _int(index: int, low: int, high: int, offset: int = 0, unit: str = "") -> Param:
    return Param(index, "number", low, high, offset=offset, unit=unit)


def _ratio(index: int) -> Param:
    return Param(index, "number", 0.1, 1.0, scale=10)


def _delay(index: int, high: float) -> Param:
    return Param(index, "number", 1.0, high, scale=10, unit="ms")


def _filters(first: int) -> dict[str, Param]:
    return {"hpf": _table(first, "hpf", "Hz"), "lpf": _table(first + 1, "lpf", "Hz")}


def _choice(index: int, choices: tuple[str, ...], offset: int = 0) -> Param:
    return Param(index, "choice", offset=offset, choices=choices)


def _delay_notes(first: int, *names: str) -> dict[str, Param]:
    return {name: _choice(first + i, NOTES) for i, name in enumerate(names)}


def _modulation(first_sync: int) -> dict[str, Param]:
    """sync and note of the modulation effects; their note slider starts at 1/16T."""
    return {"sync": Param(first_sync, "switch"), "note": _choice(first_sync + 1, NOTES[2:], offset=2)}


def _early(name: str, types: tuple[str, ...]) -> dict[str, Param]:
    return {name: _choice(0, types), "room_size": _table(1, "room_size", ""), "liveness": _int(2, 0, 10),
            "initial_delay": _table(3, "initial_delay", "ms"), "diffusion": _int(4, 0, 10), "density": _int(5, 0, 3),
            "feedback_gain": _int(6, -99, 99), "high_ratio": _ratio(7), **_filters(8)}


def _hd(second: str, high: int) -> dict[str, Param]:
    return {"reverb_time": _table(0, "reverb_time", "s"), second: _int(1, 0, high),
            "initial_delay": _table(2, "initial_delay", "ms"), "high_damp": _table(3, "high_damp", "Hz"),
            "high_ratio": _ratio(4), **_filters(5)}


_R3 = {"reverb_time": _table(0, "reverb_time", "s"), "initial_delay": _table(1, "initial_delay", "ms"),
       "high_ratio": _ratio(2), "diffusion": _int(3, 0, 10), "density": _int(4, 0, 4), **_filters(5),
       "reverb_delay": _table(7, "initial_delay", "ms"),
       "er_rev_balance": _int(8, -63, 63, offset=63),  # negative: early reflections louder, positive: reverb
       "feedback_gain": _int(9, -99, 99, unit="%")}


def _single_delay(high: float) -> dict[str, Param]:
    return {"delay": _delay(0, high), "feedback_gain": _int(1, -99, 99), "high_ratio": _ratio(2), **_filters(3),
            "sync": Param(5, "switch"), **_delay_notes(6, "note")}


PARAMETERS: dict[str, dict[str, Param]] = {
    "RevHDHall": _hd("room_size", 4),
    "RevHDRoom": _hd("room_size", 4),
    "RevHDPlate": _hd("plate_type", 2),
    "R3Hall": _R3,
    "R3Room": _R3,
    "R3Plate": _R3,
    "MonoDelay": _single_delay(2700.0),
    "PingPongDelay": _single_delay(1350.0),
    "StereoDelay": {"delay_l": _delay(0, 1350.0), "delay_r": _delay(1, 1350.0),
                    "feedback_gain_l": _int(2, -99, 99), "feedback_gain_r": _int(3, -99, 99),
                    "high_ratio": _ratio(4), **_filters(5), "sync": Param(7, "switch"),
                    **_delay_notes(8, "note_l", "note_r")},
    "DelayLCR": {"delay_l": _delay(0, 2700.0), "delay_c": _delay(1, 2700.0), "delay_r": _delay(2, 2700.0),
                 "delay_fb": _delay(3, 2700.0), "feedback_gain": _int(4, -99, 99), "high_ratio": _ratio(5),
                 **_filters(6), "level_l": _int(8, -100, 100), "level_c": _int(9, -100, 100),
                 "level_r": _int(10, -100, 100), "sync": Param(11, "switch"),
                 **_delay_notes(12, "note_l", "note_c", "note_r", "note_fb")},
    "EarlyRef": _early("er_type", ("S-Hall", "L-Hall", "Random", "Reverse", "Plate", "Spring")),
    "GateReverb": _early("gate_type", ("Type-A", "Type-B")),
    "Echo": {"delay_l": _delay(0, 1350.0), "delay_r": _delay(1, 1350.0), "delay_fb_l": _delay(2, 1350.0),
             "delay_fb_r": _delay(3, 1350.0), "feedback_gain_l": _int(4, -99, 99),
             "feedback_gain_r": _int(5, -99, 99), "xfeedback_gain": _int(6, -99, 99), "high_ratio": _ratio(7),
             **_filters(8), "sync": Param(10, "switch"),
             **_delay_notes(11, "note_l", "note_r", "note_fb_l", "note_fb_r")},
    "Chorus": {"frequency": _table(0, "lfo_frequency", "Hz"), "am_depth": _int(1, 0, 100),
               "pm_depth": _int(2, 0, 100), "mod_delay": _table(3, "mod_delay", "ms"), **_modulation(4)},
    "Flange": {"frequency": _table(0, "lfo_frequency", "Hz"), "depth": _int(1, 0, 100),
               "mod_delay": _table(2, "mod_delay", "ms"), "feedback_gain": _int(3, -99, 99), **_modulation(4)},
    "Symphonic": {"frequency": _table(0, "lfo_frequency", "Hz"), "depth": _int(1, 0, 100),
                  "mod_delay": _table(2, "mod_delay", "ms"), **_modulation(3)},
    "Phaser": {"frequency": _table(0, "lfo_frequency", "Hz"), "depth": _int(1, 0, 100),
               "feedback_gain": _int(2, -99, 99), "stage": _int(3, 3, 11), **_filters(4), **_modulation(6)},
    "DualPitch": {"pitch1": _int(0, -24, 24), "pitch2": _int(1, -24, 24), "fine1": _int(2, -50, 50),
                  "fine2": _int(3, -50, 50), "level1": _int(4, -100, 100), "level2": _int(5, -100, 100),
                  "pan1": _int(6, -63, 63, offset=63), "pan2": _int(7, -63, 63, offset=63),
                  "delay1": _table(8, "pitch_delay", "ms"), "delay2": _table(9, "pitch_delay", "ms"),
                  "feedback_gain1": _int(10, -99, 99), "feedback_gain2": _int(11, -99, 99),
                  "sync": Param(12, "switch"), **_delay_notes(13, "note1", "note2")},
}
