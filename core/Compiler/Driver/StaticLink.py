"""Portable host implementation of the closed canonical AMD64 ELF link format.

This is NOT a Monad evaluator or a validator of arbitrary machine-code
semantics. Input text is trusted executable code; only the linker envelope,
symbol inventory, ABI declarations and relocation ownership are checked.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
import struct
from typing import Mapping, Sequence

IDENT = b'\x7fELF\x02\x01\x01' + bytes(9)
EH = struct.Struct('<16sHHIQQQIHHHHHH')
SH = struct.Struct('<IIQQQQIIQQ')
PH = struct.Struct('<IIQQQQQQ')
SYM = struct.Struct('<IBBHQQ')
RELA = struct.Struct('<QQq')
SHNAMES = b'\0.text\0.rela.text\0.symtab\0.strtab\0.shstrtab\0'
NAMES = (1, 7, 18, 26, 34)
PAGE, BASE, MAX_TEXT, MAX_OBJECTS = 4096, 0x400000, 16 * 1024**2, 1024
MAX_OBJECT_BYTES = 64 * 1024**2
START = bytes.fromhex('e8 00000000 89c7 b83c000000 0f05 0f0b')


class LinkError(ValueError):
    """Malformed or incompatible closed-image input."""


def require(condition, message):
    if not condition:
        raise LinkError(message)


def align(value, boundary):
    return (value + boundary - 1) & -boundary


def symbol_name(value):
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_.$]+', value) is not None


@dataclass(frozen=True)
class Object:
    name: str
    text: bytes
    references: tuple[tuple, ...]  # (site, symbol) CALL; (site, symbol, 2) RIP LEA


@dataclass(frozen=True)
class Contract:
    arity: int
    calls: Mapping[str, int]
    addresses: tuple[str, ...] = ()
    tls: tuple[str, ...] = ()
    got: tuple[str, ...] = ()
    tls_ie: tuple[str, ...] = ()
    tls_gd: tuple[str, ...] = ()


@dataclass(frozen=True)
class Layout:
    original: bytes
    placements: tuple[tuple[str, int], ...]
    patches: tuple[tuple[int, int], ...]


def reference_parts(ref):
    """Preserve historical CALL pairs; PC32 references carry their kind."""
    require(isinstance(ref, (tuple,list)) and len(ref) in (2,3),'reference shape')
    at,name=ref[:2]
    kind=4 if len(ref)==2 else ref[2]
    require(type(at) is int and symbol_name(name) and kind in (2,4,9,19,22,23),'reference fields')
    return at,name,kind


def reference_prefix(kind):
    if kind==19:return bytes.fromhex('66 48 8d 3d')
    if kind==9:return bytes.fromhex('48 8b 05')
    if kind==22:return bytes.fromhex('64 48 8b 04 25 00000000 48 03 05')
    return bytes.fromhex('64 48 8b 04 25 00000000 48 8d 80') if kind==23 else b'\xe8' if kind==4 else b'\x48\x8d\x05'

def reference_addend(kind):
    return 0 if kind==23 else -4

TLS_RESOLVER='__tls_get_addr'
TLS_GD_BYTES=bytes.fromhex('66 48 8d 3d 00000000 66 66 48 e8 00000000')

def gd_pairs(text,refs):
    """Require the exact ABI pair in relocation order, never a free call."""
    refs=tuple(map(reference_parts,refs));pairs=[];i=0
    while i<len(refs):
        at,name,kind=refs[i]
        if kind==19:
            require(name!=TLS_RESOLVER and i+1<len(refs) and
                    refs[i+1]==(at+8,TLS_RESOLVER,4),'TLSGD resolver pair')
            require(at>=4 and text[at-4:at+12]==TLS_GD_BYTES,'TLSGD macro bytes')
            pairs.append((at-4,name));i+=2
        else:
            require(name!=TLS_RESOLVER,'reserved TLS resolver reference')
            i+=1
    return tuple(pairs)

def tls_roles(owner,refs):
    tls={name for _,name,kind in map(reference_parts,refs) if kind in (19,22,23)}
    ordinary={name for _,name,kind in map(reference_parts,refs) if kind not in (19,22,23)}
    require(owner not in tls and not tls & ordinary,'mixed TLS symbol roles')
    return tls


def parse_object(data: bytes) -> Object:
    require(EH.size <= len(data) <= MAX_OBJECT_BYTES, 'object size out of range')
    header = EH.unpack_from(data)
    shoff = header[6]
    require(header == (IDENT, 1, 62, 1, 0, 0, shoff, 0, 64, 0, 0, 64, 6, 5),
            'not canonical AMD64 ET_REL')
    require(shoff >= 64 and shoff % 8 == 0 and shoff + 6 * SH.size == len(data),
            'invalid section table bounds')
    sections = [SH.unpack_from(data, shoff + i * SH.size) for i in range(6)]
    require(sections[0] == (0,) * 10, 'nonzero null section')
    specs = ((1, 6, 0, 0, 16, 0), (4, 0, 3, 1, 8, 24),
             (2, 0, 4, 2, 8, 24), (3, 0, 0, 0, 1, 0),
             (3, 0, 0, 0, 1, 0))
    content = []
    end = EH.size
    for name, spec, record in zip(NAMES, specs, sections[1:]):
        kind, flags, link, info, alignment, entsize = spec
        at, size = record[4:6]
        require(record == (name, kind, flags, 0, at, size, link, info, alignment, entsize),
                'section metadata mismatch')
        require(at == align(end, alignment) and at + size <= shoff, 'section bounds/order')
        require(not any(data[end:at]), 'nonzero section padding')
        content.append(data[at:at + size])
        end = at + size
    require(shoff == align(end, 8) and not any(data[end:shoff]), 'section table padding')
    text, rela, symbols, strings, names = content
    require(0 < len(text) <= MAX_TEXT, 'invalid function text size')
    require(names == SHNAMES and strings.startswith(b'\0'), 'invalid string table')
    require(len(symbols) >= 3 * SYM.size and len(symbols) % SYM.size == 0,
            'invalid symbol table size')
    require(len(rela) % RELA.size == 0, 'invalid RELA table size')
    entries = list(SYM.iter_unpack(symbols))
    require(entries[0] == (0,) * 6 and entries[1] == (0, 3, 0, 1, 0, 0),
            'invalid local symbols')
    require(entries[2] == (1, 18, 0, 1, 0, len(text)), 'invalid defined function')
    names = []
    cursor = 1
    for i, record in enumerate(entries[2:], 2):
        require(record[0] == cursor, 'noncanonical symbol name offset')
        if i > 2:
            require(record in ((cursor, 16, 0, 0, 0, 0),(cursor, 22, 0, 0, 0, 0)), 'invalid undefined symbol')
        tail = strings.find(b'\0', cursor)
        require(tail > cursor, 'missing symbol name')
        try:
            name = strings[cursor:tail].decode('ascii')
        except UnicodeDecodeError as err:
            raise LinkError('non-ASCII symbol') from err
        require(symbol_name(name), 'invalid symbol name')
        names.append(name)
        cursor = tail + 1
    require(cursor == len(strings) and len(set(names)) == len(names), 'symbol table inventory')
    refs = []
    for at, info, addend in RELA.iter_unpack(rela):
        index, kind = info >> 32, info & 0xffffffff
        require(2 <= index < len(entries) and kind in (2,4,9,19,22,23) and addend == reference_addend(kind), 'unsupported RELA')
        prefix=reference_prefix(kind)
        require(len(prefix) <= at and at + 4 <= len(text) and text[at-len(prefix):at+4] == prefix+bytes(4),
                'not an unpatched symbol instruction')
        ref=(at,names[index-2])
        refs.append(ref if kind==4 else (*ref,kind))
    pairs=gd_pairs(text,refs)
    require(not pairs or names[0]!=TLS_RESOLVER,'TLS resolver cannot own a GD object')
    tls=tls_roles(names[0],refs)
    require(all(entries[i][1]==(22 if name in tls else 16) for i,name in enumerate(names[1:],3)),
            'undefined TLS symbol role')
    previous_end = 0
    for at, _, kind in sorted(map(reference_parts,refs)):
        require(at - len(reference_prefix(kind)) >= previous_end, 'overlapping symbol sites')
        previous_end = at + 4
    require(set(names[1:]) == {name for _, name, _ in map(reference_parts,refs) if name != names[0]},
            'unused or missing external symbol')
    return Object(names[0], text, tuple(refs))


def read_contracts(document) -> dict[str, Contract]:
    require(isinstance(document, dict), 'ABI manifest must be an object')
    result = {}
    for name, spec in document.items():
        require(symbol_name(name) and isinstance(spec, dict) and (set(spec)-{'addresses','tls','got','tls_ie','tls_gd'}) == {'arity', 'calls'},
                'invalid ABI manifest record')
        require(type(spec['arity']) is int and spec['arity'] >= 0, 'invalid function arity')
        calls = spec['calls']
        require(isinstance(calls, dict), 'calls must map target names to arities')
        require(all(symbol_name(k) and type(v) is int and v >= 0 for k, v in calls.items()),
                'invalid call contract')
        addresses=spec.get('addresses',[])
        require(isinstance(addresses,list) and all(symbol_name(n) for n in addresses) and
                len(set(addresses))==len(addresses),'invalid address inventory')
        tls=spec.get('tls',[])
        got=spec.get('got',[]);ie=spec.get('tls_ie',[]);gd=spec.get('tls_gd',[])
        for group in (got,ie,gd):
            require(isinstance(group,list) and all(symbol_name(n) for n in group) and len(set(group))==len(group),'invalid GOT inventory')
        require(isinstance(tls,list) and all(symbol_name(n) for n in tls) and len(set(tls))==len(tls) and not (set(tls)|set(ie)|set(gd))&(set(addresses)|set(calls)|set(got)),'invalid TLS inventory')
        require(TLS_RESOLVER not in (set(calls)|set(addresses)|set(got)|set(tls)|set(ie)|set(gd)),'reserved TLS resolver contract')
        result[name] = Contract(spec['arity'], dict(calls),tuple(addresses),tuple(tls),tuple(got),tuple(ie),tuple(gd))
    return result


def prepare(objects: Sequence[Object], entry: str, contracts: Mapping[str, Contract]) -> Layout:
    require(0 < len(objects) <= MAX_OBJECTS, 'object count out of range')
    names = {obj.name for obj in objects}
    require(len(names) == len(objects), 'duplicate function provider')
    require(names == set(contracts), 'ABI manifest does not match object inventory')
    require(entry in names and contracts[entry].arity == 0, 'missing/nonzero-arity entry')
    text = bytearray(START)
    placements = {}
    for obj in objects:
        refs=tuple(map(reference_parts,obj.references))
        require(not contracts[obj.name].tls and not contracts[obj.name].tls_ie and not contracts[obj.name].tls_gd and all(kind not in (19,22,23) for _,_,kind in refs),'closed TLS requires a thread pointer runtime')
        require(not contracts[obj.name].got and all(kind!=9 for _,_,kind in refs),'GOT requires the mixed linker')
        require(set(contracts[obj.name].calls) == {name for _, name, kind in refs if kind==4},
                f'{obj.name}: ABI call inventory differs from relocations')
        require(set(contracts[obj.name].addresses) == {name for _, name, kind in refs if kind==2},
                f'{obj.name}: address inventory differs from relocations')
        require(all(name in names for name in contracts[obj.name].addresses),
                f'{obj.name}: unresolved code address')
        for target, arity in contracts[obj.name].calls.items():
            require(target in names, f'{obj.name}: unresolved {target}')
            require(contracts[target].arity == arity, f'{obj.name}: arity mismatch for {target}')
        at = align(len(text), 16)
        require(at + len(obj.text) <= MAX_TEXT, 'linked text exceeds limit')
        placements[obj.name] = at
        text.extend(b'\xcc' * (at - len(text)))
        text.extend(obj.text)
    patches = [(1, placements[entry])]
    for obj in objects:
        patches.extend((placements[obj.name] + at, placements[target]) for at, target, _ in map(reference_parts,obj.references))
    return Layout(bytes(text), tuple(placements.items()), tuple(patches))


def encode_image(text: bytes) -> bytes:
    require(0 < len(text) <= MAX_TEXT, 'text size out of range')
    size = PAGE + len(text)
    header = EH.pack(IDENT, 2, 62, 1, BASE + PAGE, 64, 0, 0, 64, 56, 2, 0, 0, 0)
    load = PH.pack(1, 5, 0, BASE, BASE, size, size, PAGE)
    stack = PH.pack(0x6474e551, 6, 0, 0, 0, 0, 0, 16)
    return (header + load + stack).ljust(PAGE, b'\0') + text


def read_image(image: bytes) -> bytes:
    size = len(image)
    require(PAGE < size <= PAGE + MAX_TEXT, 'image size out of range')
    require(EH.unpack_from(image) == (IDENT, 2, 62, 1, BASE+PAGE, 64, 0, 0, 64, 56, 2, 0, 0, 0),
            'image ELF header mismatch')
    require(PH.unpack_from(image, 64) == (1, 5, 0, BASE, BASE, size, size, PAGE),
            'load segment mismatch')
    require(PH.unpack_from(image, 120) == (0x6474e551, 6, 0, 0, 0, 0, 0, 16),
            'non-executable stack segment mismatch')
    require(not any(image[176:PAGE]), 'nonzero image header padding')
    return image[PAGE:]


def verify_executable(objects: Sequence[Object], entry: str, contracts, image: bytes):
    layout = prepare(objects, entry, contracts)
    text = read_image(image)
    require(len(text) == len(layout.original), 'image text size mismatch')
    masked = bytearray(text)
    for at, target in layout.patches:
        # Exact prefix/opcode preservation is checked by masked replay below.
        observed = at + 4 + int.from_bytes(text[at:at+4], 'little', signed=True)
        require(observed == target, 'symbol target mismatch')
        masked[at:at+4] = bytes(4)
    require(masked == layout.original, 'bytes outside relocations changed')


def link_objects(raw_objects: Sequence[bytes], entry: str, contracts) -> tuple[bytes, Layout]:
    objects = [parse_object(raw) for raw in raw_objects]
    layout = prepare(objects, entry, contracts)
    text = bytearray(layout.original)
    for at, target in layout.patches:
        delta = target - (at + 4)
        require(-(1 << 31) <= delta < (1 << 31), 'rel32 overflow')
        struct.pack_into('<i', text, at, delta)
    image = encode_image(bytes(text))
    verify_executable(objects, entry, contracts, image)
    return image, layout
