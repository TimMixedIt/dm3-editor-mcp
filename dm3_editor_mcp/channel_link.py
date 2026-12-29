"""The Editor's Ch Link: which input channels share their processing."""

from __future__ import annotations

from .params import UINT, Spec

GROUP = Spec((("ChannelLink", 0),), "GroupId", (UINT, 1), "raw")  # 0: not linked, 1 = group A, 2 = B ...
# Linking and later changes keep these equal. Name, colour, icon, patch, head amp, digital gain, phase, pan and all
# levels stay individual per channel.
LINKED_PREFIXES = ("eq_", "hpf_", "gate_", "comp_", "mute_group")
LINKED_NAMES = ("on", "to_stereo", "delay_on", "insert_on", "insert_point")  # delay time, insert return: per channel


def is_linked(parameter: str) -> bool:
    return (parameter.startswith(LINKED_PREFIXES) or parameter in LINKED_NAMES
            or parameter.startswith("send_") and parameter.endswith(("_on", "_pre")))
