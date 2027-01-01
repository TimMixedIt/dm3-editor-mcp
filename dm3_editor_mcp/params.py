"""Settings of the DM3 input channel and head amp. Ranges and scaling follow the Editor's own parameter descriptions
(mms_Mixing.xml and mms_Processing.xml of DM3 Editor 3.1.0); values are given in natural units (dB, Hz, ms)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

FADER_OFF = -32768  # stored value; "off" in the API
# Strings as found in the factory files of DM3 Editor 3.1.0.
COLORS = ("Blue", "Orange", "Yellow", "Purple", "SkyBlue", "Pink", "Red", "Green", "Off")
ICONS = ("Blank", "Kick", "Snare", "Hi-Hat", "TomTom", "FloorTom", "Drumkit", "Perc.", "E.Bass", "A.Guitar",
         "E.Guitar", "GuitarAmp", "Trumpet", "Trombone", "Saxophone", "Flute", "Piano", "Keyboard", "Mallets",
         "Male", "Female", "Choir", "DynamicMic", "CondenserMic", "InstMic", "Headset", "SpeechMic", "Speaker",
         "SubWoofer", "Wedge", "In-Ear", "Monitor", "Effect", "Media2", "Media3", "Mixer", "PC", "Exclamation",
         "Star1", "Star2")
ANALOG_IN = 0x01400000  # rear input n (1-16) = ANALOG_IN + n - 1
UNPATCHED = 0
# Everything an input patch offers. Rear inputs are plain numbers (0 = unpatched), all others have names.
INPUTS = {0: UNPATCHED, **{n: ANALOG_IN + n - 1 for n in range(1, 17)},
          **{f"dante{n}": 0x01800000 + n - 1 for n in range(1, 17)},
          **{f"usb{n}": 0x01600000 + n - 1 for n in range(1, 19)},
          "pb_l": 0x07800000, "pb_r": 0x07800001,  # playback
          "fx1_l": 0x06400000, "fx1_r": 0x06400001, "fx2_l": 0x06400010, "fx2_r": 0x06400011}
INPUT_NAMES = {raw: name for name, raw in INPUTS.items()}

STR, INT, UINT = 0, 1, 2  # MMSXLIT field kinds


def _sources() -> dict[str, int]:
    """What an output port can carry, as offered by the Editor's output patch, with the stored value."""
    found = {"none": UNPATCHED}
    for base, names in ((0x04200000, [f"mix{i}" for i in range(1, 7)]), (0x04600000, ["stereo_l", "stereo_r"]),
                        (0x04400000, ["matrix1", "matrix2"]), (0x05200000, ["monitor_l", "monitor_r"]),
                        (0x05000000, ["cue_l", "cue_r"]), (0x05400000, ["osc"]),
                        (0x13C00000, [f"insert_ch{i}" for i in range(1, 17)]),
                        (0x14200000, [f"insert_mix{i}" for i in range(1, 7)]),
                        (0x14600000, ["insert_stereo_l", "insert_stereo_r"]),
                        (0x14400000, ["insert_matrix1", "insert_matrix2"])):
        found.update({name: base + index for index, name in enumerate(names)})
    return found


SOURCES = _sources()
SOURCE_NAMES = {raw: name for name, raw in SOURCES.items()}
def _custom_sources() -> dict[str, int]:
    """What a strip of a custom fader bank can carry, with the stored value."""
    found = {"none": UNPATCHED, "stereo_input": 0x140F7609, "fx_return1": 0x180B110C, "fx_return2": 0x182B110C,
             "stereo": 0x340A80B8, "matrix1": 0x3806800C, "matrix2": 0x3816800C, "fx_bus1": 0x3C000000,
             "fx_bus2": 0x3C100000, "monitor": 0x2C080000}
    found.update({f"ch{n}": 0x0C0316C9 + (n - 1) * 0x100000 for n in range(1, 17)})
    found.update({f"mix{n}": 0x240280BC + (n - 1) * 0x100000 for n in range(1, 7)})
    return found


CUSTOM_SOURCES = _custom_sources()
MAIN_SOURCES = {**CUSTOM_SOURCES, "main": 0x04000000}  # the master strip can also follow the panel's main fader
CUSTOM_NAMES = {raw: name for name, raw in MAIN_SOURCES.items()}
# Insert: what can come back into it (digital inputs only, as in the Editor), and where it sits in the signal path.
RETURNS = {"none": UNPATCHED, **{f"dante{n}": 0x01800000 + n - 1 for n in range(1, 17)},
           **{f"usb{n}": 0x01600000 + n - 1 for n in range(1, 19)}}
RETURN_NAMES = {raw: name for name, raw in RETURNS.items()}
INSERT_POINTS = {"pre_eq": 50, "pre_fader": 100, "post_on": 120}  # post_on: input channels and mixes only
INSERT_POINT_NAMES = {raw: name for name, raw in INSERT_POINTS.items()}


@dataclass(frozen=True, slots=True)
class Spec:
    path: tuple[tuple[str, int], ...]
    field: str
    shape: tuple[int, int]
    kind: str  # text | choice | enum | switch | number | fader | patch | source ...
    scale: int = 1
    low: int = 0  # limits and step in stored units
    high: int = 0
    step: int = 1
    unit: str = ""
    choices: tuple[str, ...] = ()

    def encode(self, name: str, value: Any) -> str | int:
        if self.kind == "text":
            if not isinstance(value, str) or len(value) > 64 or not value.isascii() or not value.isprintable():
                raise ValueError("A name is up to 64 printable ASCII characters")
            return value
        if self.kind == "choice":
            if value not in self.choices:
                raise ValueError(f"{name} must be one of {', '.join(self.choices)}")
            return value
        if self.kind == "enum":  # stored as the position in choices
            if value not in self.choices:
                raise ValueError(f"{name} must be one of {', '.join(self.choices)}")
            return self.choices.index(value)
        if self.kind == "switch":
            if not isinstance(value, bool):
                raise ValueError(f"{name} is true or false")
            return int(value)
        if self.kind == "patch":
            value = 0 if value == "none" else value
            if type(value) not in (int, str) or value not in INPUTS:
                raise ValueError("input_patch is a rear input 1-16, dante1..dante16, usb1..usb18, pb_l, pb_r, "
                                 "fx1_l, fx1_r, fx2_l, fx2_r, or 0 for unpatched")
            return INPUTS[value]
        if self.kind == "return":
            if value not in RETURNS:
                raise ValueError(f"{name} is none, dante1..dante16 or usb1..usb18")
            return RETURNS[value]
        if self.kind == "point":
            if value not in self.choices:
                raise ValueError(f"{name} must be one of {', '.join(self.choices)}")
            return INSERT_POINTS[value]
        if self.kind in ("custom", "custom_main"):
            table = MAIN_SOURCES if self.kind == "custom_main" else CUSTOM_SOURCES
            if value not in table:
                more = "main, " if self.kind == "custom_main" else ""
                raise ValueError(f"{name} is {more}none, ch1..ch16, stereo_input, fx_return1/2, mix1..mix6, stereo, "
                                 "matrix1/2, fx_bus1/2 or monitor")
            return table[value]
        if self.kind == "source":
            if value not in SOURCES:
                raise ValueError(f"{name} must be one of {', '.join(SOURCES)}")
            return SOURCES[value]
        if self.kind == "fader" and value == "off":
            return FADER_OFF
        limits = f"{self.low / self.scale:g}..{self.high / self.scale:g} {self.unit}".strip()
        if type(value) not in (int, float):
            raise ValueError(f"{name} is a number, {limits}")
        scaled = value * self.scale
        raw = round(scaled) if abs(scaled) < 1e12 else None
        if raw is None or abs(scaled - raw) > 1e-6 or not self.low <= raw <= self.high or raw % self.step:
            raise ValueError(f"{name} must be {limits} in steps of {self.step / self.scale:g}")
        return raw

    def decode(self, raw: str | int) -> str | int | float | bool:
        if self.kind == "switch":
            return bool(raw)
        if self.kind == "enum":
            return self.choices[raw] if 0 <= raw < len(self.choices) else f"raw {int(raw)}"
        if self.kind == "patch":
            return INPUT_NAMES.get(raw, f"raw {int(raw):#x}")
        if self.kind == "return":
            return RETURN_NAMES.get(raw, f"raw {int(raw):#x}")
        if self.kind == "point":
            return INSERT_POINT_NAMES.get(raw, f"raw {int(raw)}")
        if self.kind in ("custom", "custom_main"):
            return CUSTOM_NAMES.get(raw, f"raw {int(raw):#x}")
        if self.kind == "source":
            return SOURCE_NAMES.get(raw, f"raw {int(raw):#x}")
        if self.kind == "fader" and raw == FADER_OFF:
            return "off"
        if self.kind in ("number", "fader") and self.scale != 1:
            return raw / self.scale
        return raw


def _path(*names: str) -> tuple[tuple[str, int], ...]:
    return tuple((name.split(":")[0], int(name.split(":")[1]) if ":" in name else 0) for name in names)


def _switch(path, field="On"):
    return Spec(path, field, (UINT, 1), "switch")


def _number(path, field, shape, scale, low, high, step=1, unit="", kind="number"):
    return Spec(path, field, shape, kind, scale, low, high, step, unit)


def _strip() -> dict[str, Spec]:
    """Name, colour, icon and fader, which every channel and bus has."""
    label, fader = _path("Label"), _path("Fader")
    return {
        "name": Spec(label, "Name", (STR, 64), "text"),
        "color": Spec(label, "Color", (STR, 8), "choice", choices=COLORS),
        "icon": Spec(label, "Icon", (STR, 12), "choice", choices=ICONS),
        "fader": _number(fader, "Level", (INT, 2), 100, -13800, 1000, unit="dB", kind="fader"),
        "on": _switch(fader),
    }


def _send(prefix: str, path, pan: bool = True) -> dict[str, Spec]:
    specs = {
        f"{prefix}_level": _number(path, "Level", (INT, 2), 100, -13800, 1000, unit="dB", kind="fader"),
        f"{prefix}_on": _switch(path),
        f"{prefix}_pre": _switch(path, "Pre"),
    }
    if pan:
        specs[f"{prefix}_pan"] = _number(path, "Pan", (INT, 1), 1, -63, 63)
    return specs


def _sends(*kinds: str) -> dict[str, Spec]:
    specs: dict[str, Spec] = {}
    for kind, collection, count in (("mix", "ToMix", 6), ("matrix", "ToMatrix", 2), ("fx", "ToFX", 2)):
        if kind in kinds:
            for index in range(count):
                specs.update(_send(f"send_{kind}{index + 1}", _path(f"{collection}:{index}"), pan=kind != "fx"))
    return specs


def _to_stereo() -> dict[str, Spec]:
    path = _path("ToStereo")
    return {"to_stereo": _switch(path, "Assign"), "pan": _number(path, "Pan", (INT, 1), 1, -63, 63)}


def _mute_groups() -> dict[str, Spec]:
    return {f"mute_group{i + 1}": _switch(_path(f"MuteGroup:{i}"), "Assign") for i in range(6)}


def _eq() -> dict[str, Spec]:
    specs = {"eq_on": _switch(_path("PEQ"))}
    bank = ("PEQ", "Bank")
    for band, names in (("low", ("BandL",)), ("lowmid", ("Band:0",)), ("highmid", ("Band:1",)), ("high", ("BandH",))):
        path = _path(*bank, *names)
        specs[f"eq_{band}_freq"] = _number(path, "Frequency", (UINT, 4), 10, 200, 200000, unit="Hz")
        specs[f"eq_{band}_gain"] = _number(path, "Gain", (INT, 2), 100, -1800, 1800, 10, "dB")
        specs[f"eq_{band}_q"] = _number(path, "Q", (UINT, 2), 1000, 100, 16000)
    return specs


def _comp() -> dict[str, Spec]:
    comp = _path("Comp", "Bank", "Compressor")
    return {
        "comp_on": _switch(_path("Comp")),
        "comp_threshold": _number(comp, "Threshold", (INT, 2), 100, -5400, 0, 100, "dB"),
        "comp_ratio": _number(comp, "Ratio", (UINT, 1), 10, 10, 200),
        "comp_attack": _number(comp, "Attack", (INT, 1), 1, 0, 120, unit="ms"),
        "comp_release": _number(comp, "Release", (UINT, 4), 1000, 8500, 42700000, 10, "ms"),
        "comp_gain": _number(comp, "Gain", (INT, 2), 100, 0, 1800, 10, "dB"),
    }


def _insert(*points: str) -> dict[str, Spec]:
    path = _path("Insert")
    return {
        "insert_on": _switch(path),
        "insert_point": Spec(path, "Point", (UINT, 1), "point", choices=points),
        "insert_return": Spec(_path("Insert", "Module", "Patch"), "Source", (UINT, 4), "return"),
    }


def _delay() -> dict[str, Spec]:
    path = _path("Delay")
    return {"delay_on": _switch(path), "delay_ms": _number(path, "Time", (UINT, 4), 1000, 0, 1000000, 10, "ms")}


GEQ_BANDS = ("20", "25", "31.5", "40", "50", "63", "80", "100", "125", "160", "200", "250", "315", "400", "500", "630",
             "800", "1k", "1.25k", "1.6k", "2k", "2.5k", "3.15k", "4k", "5k", "6.3k", "8k", "10k", "12.5k", "16k", "20k")
GEQ_LIMIT = 15  # bands that may differ from 0 dB at the same time, as the Editor's "Available Bands" counts them


def _geq() -> dict[str, Spec]:
    specs = {"geq_on": _switch(_path("GEQ"))}
    for index, band in enumerate(GEQ_BANDS):
        specs[f"geq_{band}"] = _number(_path("GEQ", f"Band:{index}"), "Gain", (INT, 2), 100, -1500, 1500, 50, "dB")
    return specs


AUTOMIX_CHANNELS = 8  # the Editor's automixer has channels 1-8 only


def _automix() -> dict[str, Spec]:
    path = _path("AutoMixer")
    return {
        "automix_on": _switch(path),
        "automix_group": Spec(path, "Group", (UINT, 1), "enum", choices=("a", "b")),
        "automix_weight": _number(path, "Weight", (INT, 2), 100, -10000, 1500, 50, "dB"),
    }


def _channel_specs() -> dict[str, Spec]:
    hpf, gate = _path("PEQ", "Bank", "HPF"), _path("Gate", "Bank", "Gate")
    return {
        **_strip(),
        **_to_stereo(),
        **_input_patch(),
        "phase": _switch(_path("Input"), "Phase"),
        "digital_gain": _number(_path("Input"), "Gain", (INT, 2), 100, -2400, 2400, 100, "dB"),
        "hpf_on": _switch(hpf),
        "hpf_freq": _number(hpf, "Frequency", (UINT, 4), 10, 200, 6000, unit="Hz"),
        **_eq(),
        "gate_on": _switch(_path("Gate")),
        "gate_threshold": _number(gate, "Threshold", (INT, 2), 100, -7200, 0, 100, "dB"),
        "gate_range": _number(gate, "Range", (INT, 2), 100, -7200, 0, 100, "dB"),
        "gate_attack": _number(gate, "Attack", (INT, 1), 1, 0, 120, unit="ms"),
        "gate_hold": _number(gate, "Hold", (UINT, 4), 1000, 20, 1960000, 10, "ms"),
        "gate_decay": _number(gate, "Decay", (UINT, 4), 1000, 3340, 42700000, 10, "ms"),
        **_comp(),
        **_delay(),
        **_automix(),
        **_insert(*INSERT_POINTS),
        **_sends("mix", "matrix", "fx"),
        **_mute_groups(),
    }


def _cue() -> dict[str, Spec]:
    specs = {"mode": Spec((), "Mode", (UINT, 1), "enum", choices=("mix_cue", "last_cue"))}
    for side, points in (("input", ("pfl", "post_pan")), ("output", ("pfl", "afl"))):
        path = _path(side.capitalize())
        specs[f"{side}_point"] = Spec(path, "Point", (UINT, 1), "enum", choices=points)
        specs[f"{side}_trim"] = _number(path, "Trim", (INT, 2), 100, -3000, 2000, 100, "dB")
    return specs


def _monitor() -> dict[str, Spec]:
    def source(*names: str) -> Spec:
        return _switch(_path("Source", *names))

    delay = _path("Delay")
    return {
        "on": _switch(_path("Out")),
        "level": _number(_path("Level"), "Level", (INT, 2), 100, -13800, 1000, unit="dB", kind="fader"),
        "cue_interruption": _switch(_path("Cue"), "Interruption"),
        "mono": _switch(_path("Mode"), "Mono"),
        "delay_on": _switch(delay),
        "delay_ms": _number(delay, "Time", (UINT, 4), 1000, 0, 1000000, 5, "ms"),
        **{f"source_mix{i + 1}": source(f"Mix:{i}") for i in range(6)},
        **{f"source_matrix{i + 1}": source(f"Matrix:{i}") for i in range(2)},
        "source_stereo": source("Stereo:0"),  # L and R, set together
        "source_stereo_r": source("Stereo:1"),
        "source_playback": source("Playback"),
        "source_usb": source("UsbIn"),
    }


@dataclass(frozen=True, slots=True)
class Target:
    """Where the settings of one kind of channel, bus or unit live: section, collection and number of elements."""

    section: str
    path: tuple[str, ...]
    count: int
    specs: dict[str, Spec]


def _input_patch() -> dict[str, Spec]:
    return {"input_patch": Spec(_path("Patch"), "Source", (UINT, 4), "patch")}


def _returns(*sends: str) -> dict[str, Spec]:
    return {**_strip(), **_input_patch(), **_to_stereo(), **_sends(*sends), **_mute_groups()}


def _output() -> dict[str, Spec]:
    return {**_strip(), **_eq(), **_comp(), **_delay()}


OUTPUT_PORT = {"source": Spec(_path("Patch"), "Source", (UINT, 4), "source")}
CHANNEL = _channel_specs()
CUSTOM_STRIP = {"source": Spec((), "Source", (UINT, 4), "custom")}
CUSTOM_MAIN = {name: Spec((("MasterStrip", index),), "Source", (UINT, 4), "custom_main")
               for index, name in enumerate(("mixer", "custom1", "custom2", "remote"))}
INPUT = {  # head amp of a rear input, stored per port and not per channel
    "gain": _number(_path("HeadAmp"), "Gain", (INT, 2), 100, 0, 6400, 100, "dB"),
    "phantom": _switch(_path("HeadAmp"), "48V"),
}
TARGETS = {
    "channel": Target("Mixing", ("InputChannel",), 16, CHANNEL),
    "input": Target("Processing", ("BuiltIn", "InputPort"), 16, INPUT),
    "omni_out": Target("Processing", ("Omni", "OutputPort"), 8, OUTPUT_PORT),
    "dante_out": Target("Processing", ("Dante", "OutputPort"), 16, OUTPUT_PORT),
    "usb_out": Target("Processing", ("USBToHost", "OutputPort"), 18, OUTPUT_PORT),
    "stereo_input": Target("Mixing", ("StInChannel",), 2, _returns("mix", "matrix", "fx")),
    "fx_return": Target("Mixing", ("FxRtnChannel",), 4, _returns("mix", "matrix")),
    "mix": Target("Mixing", ("Mix",), 6,
                  {**_output(), **_insert(*INSERT_POINTS), **_geq(), **_to_stereo(), **_sends("matrix")}),
    "matrix": Target("Mixing", ("Matrix",), 2, {**_output(), **_insert("pre_eq", "pre_fader")}),
    "stereo": Target("Mixing", ("Stereo",), 2,
                     {**_output(), **_insert("pre_eq", "pre_fader"), **_geq(), **_sends("matrix")}),
    "fx_bus": Target("Mixing", ("FxBus",), 2, _strip()),
    "custom1": Target("ConsoleSetup", ("FaderBank", "CustomBank:0", "ChStrip"), 8, CUSTOM_STRIP),
    "custom2": Target("ConsoleSetup", ("FaderBank", "CustomBank:1", "ChStrip"), 8, CUSTOM_STRIP),
    "custom_main": Target("ConsoleSetup", ("FaderBank",), 1, CUSTOM_MAIN),
    "user_key": Target("ConsoleSetup", ("UserDefinedKeys", "Bank", "Key"), 6,
                       {name: Spec((), name.capitalize(), (STR, 16), "text")
                        for name in ("function", "parameter1", "parameter2")}),
    "automixer": Target("Setup", ("Automixer",), 1,
                        {f"bypass_{group}": _switch((("Master", i),), "Bypass") for i, group in enumerate("ab")}),
    "cue": Target("Setup", ("Cue",), 1, _cue()),
    "monitor": Target("Setup", ("Monitor",), 1, _monitor()),
    "fx": Target("FX", ("FX",), 2, {
        "bypass": _switch((), "Bypass"),
        "mix_balance": _number((), "MixBalance", (UINT, 1), 1, 0, 100, unit="%"),
    }),
}
SUMMARY = ("name", "color", "icon", "fader", "on", "input_patch")
