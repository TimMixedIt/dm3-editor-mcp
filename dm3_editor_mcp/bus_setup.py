"""The Editor's Bus Setup: stereo pairs, send point, fixed buses and pan link, with what the Editor changes along."""

from __future__ import annotations

from .params import STR, UINT, Spec

PAIRS = {"mix1_2": ("mix", 1), "mix3_4": ("mix", 3), "mix5_6": ("mix", 5), "matrix1_2": ("matrix", 1)}
SEND_POINTS = {"pre_fader": 100, "pre_eq": 50}
RELATION = (0x80, 0x01)  # stored in the left and right bus of a stereo pair; 0 when both are mono
OWN = ("name", "color", "icon", "delay_on", "delay_ms", "insert_return")  # each bus of a stereo pair keeps these
SOURCES = {"mix": ("channel", "stereo_input", "fx_return"),  # who can send to a bus of this kind
           "matrix": ("channel", "stereo_input", "fx_return", "mix", "stereo")}
STEREO_SOURCES = ("stereo_input", "fx_return")  # their strips come as L, R: panned hard into a stereo pair

RELATION_SPEC = Spec((("Signal", 0),), "Relation", (UINT, 1), "raw")
PAN_LINK = Spec((("Signal", 0),), "PanLink", (UINT, 1), "raw")
GEQ_LINK = Spec((("GEQ", 0),), "LRLink", (UINT, 1), "raw")  # mixes only
SEND_POINT = Spec((("SendPoint", 0),), "Pre", (UINT, 1), "raw")
BUS_TYPE = Spec((), "BusType", (STR, 8), "raw")  # mixes only
