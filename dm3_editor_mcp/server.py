"""Local stdio MCP server for offline DM3 show files. One open show; nothing is written until save_show_as."""

from __future__ import annotations

import functools
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, ConfigDict, StrictBool, StrictInt, StrictStr

from .showfile import COLORS, FIELDS, ICONS, Change, ShowFile

server = MCPServer("dm3-editor")
_state: dict[str, Any] = {}


class ChannelChange(BaseModel):
    """fader in 0.01 dB (-13800..1000, -32768 = off), on = true|false, input_patch = rear input 1-16 (0 = unpatched)."""

    model_config = ConfigDict(extra="forbid")
    channel: StrictInt
    parameter: StrictStr
    value: StrictStr | StrictBool | StrictInt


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
    return {"path": path, "channels": _state["show"].channels()}


@_tool
def get_channels() -> dict[str, Any]:
    """Current values of all input channels, including staged changes."""
    return {"channels": _show().channels(), "parameters": list(FIELDS), "colors": list(COLORS), "icons": list(ICONS)}


@_tool
def set_channels(changes: list[ChannelChange], preview: bool = False) -> dict[str, Any]:
    """Stage a batch of channel settings (name, color, icon, fader, on, input_patch). Invalid batches change nothing."""
    show, differences = _show().edit(Change(c.channel, c.parameter, c.value) for c in changes)
    if not preview:
        _state["show"] = show
        _state["changes"] += differences
    return {"preview": preview, "differences": differences}


@_tool
def save_show_as(path: str) -> dict[str, Any]:
    """Write the show with all staged changes to a new .dm3f plus <path>.audit.json. Never overwrites."""
    audit = {"source": _state.get("source"), "changes": _state.get("changes", [])}
    return {"saved": str(_show().save_as(path, audit)), "changes": len(audit["changes"])}


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()
