"""Local stdio MCP server for offline DM3 show files. One open show; nothing is written until save_show_as."""

from __future__ import annotations

import functools
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, ConfigDict, StrictBool, StrictFloat, StrictInt, StrictStr

from . import params
from .showfile import INPUT, Change, ShowFile

server = MCPServer("dm3-editor")
_state: dict[str, Any] = {}


class ChannelChange(BaseModel):
    """One channel setting. dB, Hz and ms as numbers; fader also "off"; input_patch = rear input 1-16 (0 = unpatched);
    pan -63..63; switches true|false. get_parameters lists all names with their ranges."""

    model_config = ConfigDict(extra="forbid")
    channel: StrictInt
    parameter: StrictStr
    value: StrictStr | StrictBool | StrictInt | StrictFloat


class InputChange(BaseModel):
    """Head amp of one rear input 1-16: gain 0..64 dB in whole dB, phantom (+48V) true|false."""

    model_config = ConfigDict(extra="forbid")
    input: StrictInt
    parameter: StrictStr
    value: StrictBool | StrictInt | StrictFloat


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
def open_show(path: str) -> dict[str, Any]:
    """Open a .dm3f show file saved by DM3 Editor. The file itself is never changed."""
    _state.update(show=ShowFile.open(path), source=path, changes=[])
    return {"path": path, "channels": _state["show"].channels(), "inputs": _state["show"].inputs()}


@_tool
def get_parameters() -> dict[str, Any]:
    """All settable channel and input parameters with units, ranges, colors and icons."""
    def describe(spec: params.Spec) -> dict[str, Any]:
        if spec.kind not in ("number", "fader"):
            return {"type": spec.kind}
        return {"type": spec.kind, "min": spec.low / spec.scale, "max": spec.high / spec.scale,
                "step": spec.step / spec.scale, "unit": spec.unit}

    return {"channel": {n: describe(s) for n, s in params.CHANNEL.items()},
            "input": {n: describe(s) for n, s in params.INPUT.items()},
            "colors": list(params.COLORS), "icons": list(params.ICONS)}


@_tool
def get_channels(channel: int | None = None) -> dict[str, Any]:
    """Without a channel: overview of all 16 channels and head amps. With a channel: all its settings."""
    if channel is not None:
        return _show().channel(channel)
    return {"channels": _show().channels(), "inputs": _show().inputs()}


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
def save_show_as(path: str) -> dict[str, Any]:
    """Write the show with all staged changes to a new .dm3f plus <path>.audit.json. Never overwrites."""
    audit = {"source": _state.get("source"), "changes": _state.get("changes", [])}
    return {"saved": str(_show().save_as(path, audit)), "changes": len(audit["changes"])}


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()
