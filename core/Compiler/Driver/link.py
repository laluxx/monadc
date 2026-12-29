#!/usr/bin/env python3
"""Link canonical Compiler ELF64 objects directly, with no external linker."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import tempfile

from Console import Console
from StaticLink import (LinkError, MAX_OBJECTS, MAX_OBJECT_BYTES, link_objects,
                        read_contracts)


def unique_pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise LinkError(f'duplicate manifest key: {key}')
        result[key] = value
    return result


def atomic_publish(output, image):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, prefix='.' + output.name + '.',
                                         delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(image)
            stream.flush()
            os.fchmod(stream.fileno(), 0o755)
            os.fsync(stream.fileno())
        os.replace(temporary, output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('objects', nargs='+', type=Path)
    parser.add_argument('--entry', default='main')
    parser.add_argument('--abi-manifest', required=True, type=Path,
                        help='JSON map of defined names to arity and calls')
    parser.add_argument('-o', '--output', required=True, type=Path)
    parser.add_argument('--ui', choices=('auto', 'plain', 'live'), default='auto')
    parser.add_argument('--map', action='store_true', help='print linked function offsets to stdout')
    args = parser.parse_args()
    ui = Console(args.ui)
    try:
        if not 0 < len(args.objects) <= MAX_OBJECTS:
            raise LinkError('object count out of range')
        output = args.output.resolve()
        inputs = [p.resolve(strict=True) for p in [*args.objects, args.abi_manifest]]
        if output in inputs or any(output.exists() and output.samefile(p) for p in inputs):
            raise LinkError('output aliases an input')
        if args.output.is_symlink():
            raise LinkError('output is a symbolic link')
        if args.abi_manifest.stat().st_size > MAX_OBJECT_BYTES:
            raise LinkError('manifest too large')
        contracts = read_contracts(json.loads(args.abi_manifest.read_text(), object_pairs_hook=unique_pairs))
        objects = []
        total = 0
        for i, path in enumerate(args.objects, 1):
            with path.open('rb') as stream:
                raw = stream.read(MAX_OBJECT_BYTES + 1)
            total += len(raw)
            if len(raw) > MAX_OBJECT_BYTES or total > MAX_OBJECT_BYTES:
                raise LinkError('object input byte limit exceeded')
            objects.append(raw)
            ui.progress('read objects', i, len(args.objects))
        from GlobalLink import split_objects, link_global_objects
        codes, data = split_objects(objects)
        image, layout = (link_global_objects(objects, args.entry, contracts) if data or any(c.got or c.tls_gd for c in contracts.values()) else
                         link_objects(objects, args.entry, contracts))
        atomic_publish(args.output, image)
        ui.status('PASS', 'monad link', f'{len(layout.placements)} functions; {len(layout.patches)} code patches; {len(image)} bytes')
        if args.map:
            for name, offset in layout.placements:
                print(f'{0x401000 + offset:016x} {name}')
        return 0
    except (OSError, ValueError, RecursionError) as err:
        ui.status('FAIL', 'monad link', str(err))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
