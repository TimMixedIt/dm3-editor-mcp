"""Bounded parsing and byte-preserving replacement of Yamaha MBDF records.

The record and schema walking logic is adapted from Michael Lewis's
show-file-skills, commit 597833c7d341fa909c75e3e30563063a4ffc2d63.
See LICENSES/show-file-skills-MIT.txt for the copyright and license.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import struct
import zlib


HEADER_SIZE = 0x48
MAGIC = b"#YAMAHA MBDF"
MAX_PROJECT_SIZE = 120 * 1024 * 1024
MAX_ENTRY_SIZE = 4 * 1024 * 1024
MAX_INFLATED_SIZE = 160 * 1024 * 1024
MMS_TAGS = (b"#MMS FIELD\0\0", b"#MMS FACADE\0")
FILE_TAG = b"#FILE".ljust(12, b"\0")
END_TAG = b"#END".ljust(12, b"\0")


class FormatError(ValueError):
    """The selected format is unsupported, damaged, or ambiguous."""


def _ascii(raw: bytes) -> str:
    value = raw.split(b"\0", 1)[0].decode("ascii", errors="replace")
    if any(not " " <= character <= "~" for character in value):
        raise FormatError("Invalid ASCII identifier in MBDF structure")
    return value


def _align(size: int) -> int:
    return (size + 3) & ~3


@dataclass(frozen=True, slots=True)
class Header:
    kind: str
    model: str
    version_bytes: bytes

    @classmethod
    def parse(cls, data: bytes) -> Header:
        if (len(data) < HEADER_SIZE or not data.startswith(MAGIC)
                or data[0x18:0x24] != b"\0\0\0\x24" + bytes(8)):
            raise FormatError("Invalid or unsupported Yamaha MBDF header")
        return cls(_ascii(data[12:24]), _ascii(data[0x24:0x34]), data[0x34:0x38])

    @property
    def version(self) -> str | None:
        tag, major, minor, reserved = self.version_bytes
        return f"V{major}.{minor:02d}" if tag == ord("V") and reserved == 0 else None


@dataclass(frozen=True, slots=True)
class Record:
    tag: bytes
    start: int
    end: int
    name: str = ""
    group: str = ""
    body_start: int = 0
    body_size: int = 0


@dataclass(slots=True)
class Budget:
    bytes_left: int = MAX_INFLATED_SIZE
    records_left: int = 60_000
    schema_cache: dict[bytes, Collection] = field(default_factory=dict)
    schema_entries_left: int = 150_000

    def inflate(self, compressed: bytes) -> bytes:
        limit = min(MAX_ENTRY_SIZE, self.bytes_left)
        stream = zlib.decompressobj()
        try:
            payload = stream.decompress(compressed, limit + 1)
        except zlib.error as exc:
            raise FormatError("Invalid zlib stream or Adler-32 checksum") from exc
        if len(payload) > limit or stream.unconsumed_tail or not stream.eof:
            raise FormatError("Truncated or oversized zlib stream")
        if stream.unused_data.strip(b"\0"):
            raise FormatError("Unexpected bytes after the zlib stream")
        self.bytes_left -= len(payload)
        return payload


@dataclass(frozen=True, slots=True)
class Container:
    data: bytes
    header: Header
    records: tuple[Record, ...]

    @classmethod
    def parse(cls, data: bytes, budget: Budget, *, nested: bool = False) -> Container:
        if len(data) > (MAX_ENTRY_SIZE if nested else MAX_PROJECT_SIZE):
            raise FormatError("MBDF container exceeds the supported size")
        header = Header.parse(data)
        records: list[Record] = []
        pos = HEADER_SIZE
        while pos + 12 <= len(data) and len(records) < 4000:
            budget.records_left -= 1
            if budget.records_left < 0:
                raise FormatError("Too many MBDF records across the project")
            tag = data[pos:pos + 12]
            if tag == END_TAG:
                if data[pos + 12:] != bytes(24):
                    raise FormatError("Invalid MBDF end marker or trailing data")
                records.append(Record(tag, pos, len(data)))
                return cls(data, header, tuple(records))
            if tag in MMS_TAGS:
                record = _mms_record(data, pos, tag)
            elif tag == FILE_TAG:
                record = _file_record(data, pos)
            else:
                raise FormatError(f"Unsupported MBDF record at offset 0x{pos:x}")
            records.append(record)
            pos = record.end
        raise FormatError("Missing MBDF end marker or too many records")

    def raw(self, record: Record) -> bytes:
        return self.data[record.start:record.end]

    def open_entry(self, record: Record, budget: Budget) -> Container:
        body = self.data[record.body_start:record.body_start + record.body_size]
        return self.parse(budget.inflate(body), budget, nested=True)

    def replace_entries(self, replacements: dict[Record, bytes]) -> bytes:
        output = [self.data[:HEADER_SIZE]]
        for record in self.records:
            if record not in replacements:
                output.append(self.raw(record))
                continue
            packed = zlib.compress(replacements[record], level=1)
            prefix = bytearray(self.data[record.start:record.body_start])
            struct.pack_into(">I", prefix, 28, len(packed))
            output.extend((bytes(prefix), packed, bytes(_align(len(packed)) - len(packed))))
        return b"".join(output)

    def insert_entry(self, index: int, group: str, name: str, payload: bytes) -> bytes:
        """Return the container with a new file entry in front of record `index`; all existing bytes stay as they are."""
        if not 0 <= index < len(self.records):
            raise FormatError("A new entry must be placed in front of an existing record")
        if any(record.tag == FILE_TAG and (record.group, record.name) == (group, name) for record in self.records):
            raise FormatError(f"Entry already exists: {group}/{name}")
        group_raw, name_raw = group.encode("ascii"), name.encode("ascii")
        if not 1 <= len(group_raw) <= 12 or not 1 <= len(name_raw) <= 200:
            raise FormatError("Invalid MBDF file entry name")
        packed = zlib.compress(payload, level=1)
        entry = b"".join((FILE_TAG, group_raw.ljust(12, b"\0"),
                          struct.pack(">IIIHHI", len(name_raw) + 8, len(packed), 0, len(name_raw), 0, 8),
                          name_raw.ljust(_align(len(name_raw)), b"\0"), packed, bytes(_align(len(packed)) - len(packed))))
        at = self.records[index].start
        return self.data[:at] + entry + self.data[at:]

    def remove_entry(self, index: int) -> bytes:
        """Return the container without file entry `index`; all other bytes stay as they are."""
        record = self.records[index]
        if record.tag != FILE_TAG:
            raise FormatError("Only file entries can be removed")
        return self.data[:record.start] + self.data[self.records[index + 1].start:]


def _mms_record(data: bytes, pos: int, tag: bytes) -> Record:
    if pos + 36 > len(data):
        raise FormatError("Truncated MMS record header")
    extension, size, reserved = struct.unpack_from(">III", data, pos + 24)
    body = pos + 36 + extension
    end = _align(body + size)
    if reserved or size < 88 or end > len(data) or data[body:body + 8] != b"MMSXLIT\0":
        raise FormatError("Invalid MMS record dimensions or signature")
    return Record(tag, pos, end, _ascii(data[pos + 12:pos + 24]), body_start=body, body_size=size)


def _file_record(data: bytes, pos: int) -> Record:
    if pos + 44 > len(data):
        raise FormatError("Truncated MBDF file entry")
    header_size, size, zero1, name_size, zero2, eight = struct.unpack_from(">IIIHHI", data, pos + 24)
    if header_size != name_size + 8 or eight != 8 or zero1 or zero2 or not 1 <= name_size <= 200:
        raise FormatError("Invalid MBDF file entry header")
    name_start = pos + 44
    body = name_start + _align(name_size)
    end = _align(body + size)
    if end > len(data):
        raise FormatError("Truncated MBDF file entry body")
    name = _ascii(data[name_start:name_start + name_size])
    if len(name) != name_size or "/" in name or "\\" in name or name in (".", ".."):
        raise FormatError("Invalid MBDF file entry name")
    return Record(FILE_TAG, pos, end, name, _ascii(data[pos + 12:pos + 24]), body, size)


@dataclass(frozen=True, slots=True)
class Parameter:
    name: str
    kind: int
    size: int
    count: int
    bit_offset: int


@dataclass(frozen=True, slots=True)
class Collection:
    name: str
    offset: int
    size: int
    count: int
    parameter_end: int
    parameters: tuple[Parameter, ...]
    children: tuple[Collection, ...]

    def child(self, name: str, *, disjoint: bool = False) -> Collection:
        matches = [child for child in self.children if child.name == name]
        if len(matches) != 1:
            raise FormatError(f"Missing or ambiguous collection {self.name}/{name}")
        child = matches[0]
        if disjoint:
            end = child.offset + child.size * child.count
            if child.offset < self.parameter_end or any(
                other is not child and child.offset < other.offset + other.size * other.count
                and other.offset < end for other in self.children
            ):
                raise FormatError(f"Overlapping collections at {self.name}/{name}")
        return child


def _read_collection(schema: bytes, offset: int, boundary: int, depth: int,
                     budget: Budget) -> tuple[Collection, int]:
    if depth > 16 or offset + 48 > boundary or schema[offset:offset + 4] != b"COL0":
        raise FormatError("Invalid MMSXLIT collection header")
    parameter_bytes, child_bytes, relative, size, count = struct.unpack_from("<5I", schema, offset + 28)
    parameter_offset = offset + 48
    children_offset = parameter_offset + parameter_bytes
    end = children_offset + child_bytes
    budget.schema_entries_left -= 1 + parameter_bytes // 32
    if parameter_bytes % 32 or end > boundary or budget.schema_entries_left < 0 or not size or not count:
        raise FormatError("Invalid or oversized MMSXLIT collection")

    parameters = []
    cursor_bits = 0
    for pos in range(parameter_offset, children_offset, 32):
        kind = schema[pos + 3]
        width, elements = struct.unpack_from("<HH", schema, pos + 4)
        if schema[pos:pos + 3] != b"PR " or kind > 2 or width > 4096 or (kind == 0 and not width):
            raise FormatError("Invalid MMSXLIT parameter descriptor")
        if width:
            cursor_bits = (cursor_bits + 7) // 8 * 8
        parameters.append(Parameter(_ascii(schema[pos + 8:pos + 32]), kind, width, elements, cursor_bits))
        cursor_bits += elements * (width * 8 if width else 1)
    parameter_end = (cursor_bits + 7) // 8
    if parameter_end > size:
        raise FormatError("MMSXLIT parameters exceed their collection")

    children = []
    pos = children_offset
    while pos < end:
        child, pos = _read_collection(schema, pos, end, depth + 1, budget)
        if child.offset + child.size * child.count > size:
            raise FormatError("Nested MMSXLIT collection exceeds its parent")
        children.append(child)
    return Collection(_ascii(schema[offset + 4:offset + 28]), relative, size, count,
                      parameter_end, tuple(parameters), tuple(children)), end


@dataclass(frozen=True, slots=True)
class FieldLocation:
    offset: int
    kind: int
    width: int
    bit: int

    @property
    def region(self) -> slice:
        return slice(self.offset, self.offset + max(1, self.width))

    def read(self, data: bytes) -> str | int:
        raw = data[self.region]
        if self.width == 0:
            return (raw[0] >> self.bit) & 1
        if self.kind == 0:
            try:
                return raw.split(b"\0", 1)[0].decode("utf-8")
            except UnicodeDecodeError as error:
                raise FormatError("Invalid UTF-8 in an MMSXLIT text field") from error
        return int.from_bytes(raw, "little", signed=self.kind == 1)

    def write(self, data: bytearray, value: str | int) -> None:
        if self.width == 0:
            mask = 1 << self.bit
            data[self.offset] = (data[self.offset] & ~mask) | (int(value) << self.bit)
        elif self.kind == 0:
            _, _, padding = data[self.region].partition(b"\0")
            if padding.strip(b"\0"):
                raise FormatError("Unexpected bytes after the string terminator")
            if not isinstance(value, str):
                raise TypeError("Expected text")
            encoded = value.encode("ascii")
            if len(encoded) > self.width:  # the Editor itself writes a full-width text (EXTERNAL INPUT 1) without a terminator
                raise FormatError("Text does not fit its MMSXLIT field")
            data[self.region] = encoded.ljust(self.width, b"\0")
        else:
            data[self.region] = int(value).to_bytes(self.width, "little", signed=self.kind == 1)


@dataclass(frozen=True, slots=True)
class Section:
    function: str
    schema_md5: str
    data_start: int
    root: Collection

    @classmethod
    def parse(cls, container: Container, record: Record, budget: Budget) -> Section:
        data, start = container.data, record.body_start
        schema_start = start + 88
        zero, schema_size, data_size = struct.unpack_from("<III", data, start + 76)
        if zero or 88 + schema_size + data_size != record.body_size:
            raise FormatError(f"Inconsistent MMSXLIT lengths for {record.name}")
        value_start = schema_start + schema_size
        schema = data[schema_start:value_start]
        checksum = hashlib.md5(schema, usedforsecurity=False).hexdigest()
        if checksum.encode("ascii") != data[start + 44:start + 76]:
            raise FormatError(f"MMSXLIT schema MD5 mismatch for {record.name}")
        root = budget.schema_cache.get(schema)
        if root is None:
            root, end = _read_collection(schema, 0, len(schema), 0, budget)
            if end != len(schema):
                raise FormatError(f"Trailing bytes in MMSXLIT schema for {record.name}")
            if len(budget.schema_cache) < 128:
                budget.schema_cache[schema] = root
        if root.size * root.count > data_size:
            raise FormatError(f"MMSXLIT root exceeds payload for {record.name}")
        return cls(_ascii(data[start + 8:start + 24]), checksum, value_start, root)

    def text_slice(self, path: tuple[tuple[str, int], ...], field: str, width: int,
                   *, disjoint: bool = False) -> slice:
        return self.locate(path, field, (0, width), disjoint=disjoint).region

    def locate(self, path: tuple[tuple[str, int], ...], field: str, shape: tuple[int, int],
               *, disjoint: bool = False) -> FieldLocation:
        collection, start = self.root, self.data_start
        for key, index in path:
            collection = collection.child(key, disjoint=disjoint)
            if not 0 <= index < collection.count:
                raise FormatError(f"Channel or field index outside schema for {key}")
            start += collection.offset + index * collection.size
        fields = [parameter for parameter in collection.parameters if parameter.name == field]
        if len(fields) != 1 or (fields[0].kind, fields[0].size, fields[0].count) != (*shape, 1):
            raise FormatError(f"Missing, ambiguous or unsupported field {collection.name}/{field}")
        parameter = fields[0]
        relative, bit = divmod(parameter.bit_offset, 8)
        if disjoint and any(
            child.offset < relative + max(1, parameter.size) and relative < child.offset + child.size * child.count
            for child in collection.children
        ):
            raise FormatError(f"Child data overlaps {collection.name}/{field}")
        return FieldLocation(start + relative, parameter.kind, parameter.size, bit)

    def locate_field(self, path: tuple[tuple[str, int], ...], field: str, element: int = 0,
                     *, writing: bool = False) -> tuple[FieldLocation, Parameter]:
        """Locate any field by schema path (zero-based indices). `element` picks an entry of a parameter array."""
        collection, start = self.root, self.data_start
        for key, index in path:
            collection = collection.child(key, disjoint=writing)
            if not 0 <= index < collection.count:
                raise FormatError(f"Index {index} outside 0..{collection.count - 1} for {key}")
            start += collection.offset + index * collection.size
        matches = [parameter for parameter in collection.parameters if parameter.name == field]
        if len(matches) != 1:
            raise FormatError(f"Missing or ambiguous field {collection.name}/{field}")
        parameter = matches[0]
        if not 0 <= element < parameter.count:
            raise FormatError(f"Element {element} outside 0..{parameter.count - 1} for {field}")
        if parameter.size:
            relative, bit = parameter.bit_offset // 8 + element * parameter.size, 0
        else:
            relative, bit = divmod(parameter.bit_offset + element, 8)
        if writing and any(child.offset < relative + max(1, parameter.size) and relative < child.offset + child.size * child.count
                           for child in collection.children):
            raise FormatError(f"Child data overlaps {collection.name}/{field}")
        return FieldLocation(start + relative, parameter.kind, parameter.size, bit), parameter

    def locate_block(self, path: tuple[tuple[str, int], ...]) -> tuple[int, int]:
        """Absolute (start, size) of one collection instance, zero-based indices."""
        collection, start = self.root, self.data_start
        for key, index in path:
            collection = collection.child(key, disjoint=True)
            if not 0 <= index < collection.count:
                raise FormatError(f"Index {index} outside 0..{collection.count - 1} for {key}")
            start += collection.offset + index * collection.size
        return start, collection.size

