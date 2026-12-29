"""Scenes: the user bank B of a show. Bank A holds the factory scenes and stays as it is.

A scene is a file entry with the mixing, processing and effect data of one state, listed by name in the scene list.
"""

from __future__ import annotations

from datetime import datetime
import uuid

from .mbdf import Budget, Container, FILE_TAG, FormatError, HEADER_SIZE, MMS_TAGS, Section

LIST_GROUP = "SceneList"
USER_GROUP = "Scene:B"
SLOTS = 100  # B00..B99
USER_BANK = 1
FADING = (("InputChannel", 16), ("StInChannel", 2), ("FxRtnChannel", 4), ("Mix", 6), ("Matrix", 2), ("FxBus", 2),
          ("Stereo", 2))


def _records(container: Container, budget: Budget) -> dict[str, tuple]:
    return {section.function: (record, section) for record in container.records if record.tag in MMS_TAGS
            for section in [Section.parse(container, record, budget)]}


def _lists(outer: Container, budget: Budget):
    """(record, inner bytes, section) of every copy of the scene list."""
    found = []
    for record in outer.records:
        if record.tag == FILE_TAG and record.group == LIST_GROUP:
            inner = outer.open_entry(record, budget)
            found.append((record, inner.data, _records(inner, budget)["SceneList"][1]))
    if not found:
        raise FormatError("The show has no scene list")
    return found


def _file_name(section: Section, data: bytes, number: int) -> str:
    return section.locate_field((("Bank", USER_BANK), ("Info", number)), "FileName")[0].read(data)


def _text(section: Section, data: bytes, field: str) -> str:
    return section.locate_field((("Info", 0),), field)[0].read(data)


def listing(show: bytes) -> list[dict]:
    budget = Budget()
    outer = Container.parse(show, budget)
    main = [entry for entry in _lists(outer, budget) if entry[0].name.endswith(".bup")] or _lists(outer, budget)
    _, data, section = main[0]
    entries = {r.name: r for r in outer.records if r.tag == FILE_TAG and r.group == USER_GROUP}
    result = []
    for number in range(SLOTS):
        name = _file_name(section, data, number)
        if not name:
            continue
        if name not in entries:
            raise FormatError(f"Scene B{number:02d} is listed but its data is missing")
        scene = outer.open_entry(entries[name], budget)
        info = _records(scene, budget)["SceneInfo"][1]
        result.append({"number": number, "title": _text(info, scene.data, "Title"),
                       "comment": _text(info, scene.data, "Comment")})
    return result


def _scene_file(current: bytes, title: str, comment: str, now: datetime, budget: Budget) -> bytes:
    """The scene the Editor would store from this current memory."""
    container = Container.parse(current, budget, nested=True)
    records = _records(container, budget)
    record, info = records["SceneInfo"]
    buffer = bytearray(current)

    def put(path, field, value):
        info.locate_field(path, field, writing=True)[0].write(buffer, value)

    for field, value in (("ProductSubName", "DM3"), ("Title", title), ("Comment", comment)):
        put((("Info", 0),), field, value)
    for field, value in (("Year", now.year), ("Month", now.month), ("Day", now.day), ("Hour", now.hour),
                         ("Minute", now.minute), ("Second", now.second)):
        put((("Info", 0), ("TimeStamp", 0)), field, value)
    for collection, count in FADING:
        for index in range(count):
            put((("Fading", 0), (collection, index)), "On", 1)
    header = current[:12] + b"Scene".ljust(12, b"\0") + current[24:HEADER_SIZE - 16] + uuid.uuid4().bytes
    body = [bytes(buffer[record.start:record.end])]
    body += [container.raw(records[name][0]) for name in ("Mixing", "Processing", "FX")]
    return header + b"".join(body) + container.raw(container.records[-1])


def store(show: bytes, current: bytes, number: int, title: str, comment: str, overwrite: bool,
          now: datetime | None = None) -> bytes:
    """The show with the current memory stored as scene B<number>."""
    if type(number) is not int or not 0 <= number < SLOTS:
        raise ValueError(f"A scene number is 0..{SLOTS - 1} (B00..B99)")
    for label, text, limit in (("title", title, 64), ("comment", comment, 128)):
        if not isinstance(text, str) or len(text) > limit or not text.isascii() or not (text.isprintable() or not text):
            raise ValueError(f"A scene {label} is up to {limit} printable ASCII characters")
    if not title:
        raise ValueError("A scene needs a title")
    budget = Budget()
    outer = Container.parse(show, budget)
    lists = _lists(outer, budget)
    used = {_file_name(section, data, number) for _, data, section in lists} - {""}
    if len(used) > 1:
        raise FormatError(f"The copies of the scene list disagree about B{number:02d}")
    payload = _scene_file(current, title, comment, now or datetime.now(), budget)
    if used:
        if not overwrite:
            raise ValueError(f"Scene B{number:02d} exists already; pass overwrite to replace it")
        name = used.pop()
        record = next((r for r in outer.records
                       if r.tag == FILE_TAG and (r.group, r.name) == (USER_GROUP, name)), None)
        if record is None:
            raise FormatError(f"Scene B{number:02d} is listed but its data is missing")
        return outer.replace_entries({record: payload})
    name = f"{uuid.uuid4().hex.upper()}.dm3s"
    replacements = {}
    for record, data, section in lists:
        buffer = bytearray(data)
        section.locate_field((("Bank", USER_BANK), ("Info", number)), "FileName", writing=True)[0].write(buffer, name)
        replacements[record] = bytes(buffer)
    listed = Container.parse(outer.replace_entries(replacements), Budget())
    index = next(i for i, r in enumerate(listed.records) if r.tag == FILE_TAG and r.group == LIST_GROUP)
    return listed.insert_entry(index, USER_GROUP, name, payload)
