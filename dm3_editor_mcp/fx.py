"""DM3 effect types and the meaning of their stored values (FX/Param/Bank/Value[64]).

The defaults are what DM3 Editor 3.1.0 stores right after a type is selected. Parameter positions and value tables
were found by writing distinct values into a show and reading them off the Editor. Ranges follow the DM3 reference
manual. Types without an entry in PARAMETERS can be selected, but their settings cannot be named yet."""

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


TABLES: dict[str, dict[int, float]] = {  # stored value -> value shown by the Editor
    "reverb_time": {i: _reverb_time(i) for i in range(70)},
    "initial_delay": {i: round(0.1 + i * 199.9 / 127, 1) for i in range(128)},
    "high_damp": {i: _r20(i) for i in range(34, 61)},
    "hpf": {i: _r40(i) for i in range(1, 105)},
    "lpf": {i: _r40(i) for i in range(16, 117)},
}
THRU = {"hpf": 0, "lpf": 117}


@dataclass(frozen=True, slots=True)
class Param:
    index: int
    kind: str  # table | number | switch
    low: float = 0
    high: float = 0
    table: str = ""
    scale: int = 1  # stored = value * scale + offset
    offset: int = 0
    unit: str = ""

    def describe(self) -> dict[str, Any]:
        if self.kind == "switch":
            return {"type": "switch"}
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
            "sync": Param(5, "switch")}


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
                    "high_ratio": _ratio(4), **_filters(5), "sync": Param(7, "switch")},
    "DelayLCR": {"delay_l": _delay(0, 2700.0), "delay_c": _delay(1, 2700.0), "delay_r": _delay(2, 2700.0),
                 "delay_fb": _delay(3, 2700.0), "feedback_gain": _int(4, -99, 99), "high_ratio": _ratio(5),
                 **_filters(6), "level_l": _int(8, -100, 100), "level_c": _int(9, -100, 100),
                 "level_r": _int(10, -100, 100), "sync": Param(11, "switch")},
}
