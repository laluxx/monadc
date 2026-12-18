#!/usr/bin/env python3
"""Safe, timed command-line front end for the actual Monad bootstrap binary.

This driver does not parse or compile Monad. It isolates the existing CLI's
temporary assembly and output, then publishes a validated artifact atomically.
"""
from __future__ import annotations

import argparse
import math
import os
from pathlib import Path
import shutil
import stat
import tempfile
import time

from Console import Console
from Host import is_elf, process


def publish(source, destination):
    # Same-filesystem rename: failed or interrupted compilation cannot clobber
    # a previous executable. The caller has explicitly requested this output.
    fd, pending = tempfile.mkstemp(prefix='.monad-', dir=destination.parent)
    try:
        with os.fdopen(fd, 'wb') as out, source.open('rb') as inp:
            shutil.copyfileobj(inp, out)
            os.fchmod(out.fileno(), stat.S_IMODE(source.stat().st_mode) & 0o777)
            out.flush()
            os.fsync(out.fileno())
        os.replace(pending, destination)
    finally:
        if os.path.exists(pending):
            os.unlink(pending)


def compile_file(source, destination, compiler, timeout, assembly, console):
    started = time.monotonic()
    try:
        if not source.is_file():
            raise ValueError(f'not a source file: {source}')
        if (source.resolve() == destination.resolve()
                or (destination.exists() and source.samefile(destination))):
            raise ValueError('input and output refer to the same file')
        if not destination.parent.is_dir():
            raise ValueError(f'missing output directory: {destination.parent}')
        with tempfile.TemporaryDirectory(prefix='monad-compile-') as name:
            cwd = Path(name)
            # Snapshot bytes; the internal assembler is never handed a user
            # output path. Copying is legitimate for the closed-text language.
            staged_source = cwd / 'input.mon'
            shutil.copyfile(source, staged_source)
            staged_output = cwd / 'output'
            console.progress('monad compile', 0, 2)
            result = process([compiler, staged_source, '-o', staged_output], cwd, timeout,
                             tick=(lambda: console.progress('monad compile', 0, 2))
                             if console.live else None)
            console.clear()
            if result.get('returncode') != 0 or 'error' in result:
                # Compiler diagnostics may be printed to stdout; keep our
                # front-end's stdout reserved and send both streams to stderr.
                diagnostic = bytes.fromhex(result.get('stdout_hex', '')).decode(errors='replace')
                if diagnostic:
                    console.write(diagnostic.rstrip())
                if result.get('stderr'):
                    console.write(result['stderr'].rstrip())
                console.status('FAIL', 'monad compile',
                               result.get('error', f'exit {result.get("returncode")}'))
                return 1
            if not is_elf(staged_output):
                raise ValueError('compiler did not produce an executable Linux x86-64 ELF')
            artifact = Path(str(staged_output) + '.s') if assembly else staged_output
            if artifact.is_symlink() or not artifact.is_file():
                raise ValueError('compiler did not produce its assembly sidecar')
            console.progress('monad compile', 1, 2)
            publish(artifact, destination)
    except (OSError, ValueError) as exc:
        console.status('FAIL', 'monad compile', str(exc))
        return 1
    finally:
        console.finish()
    console.status('PASS', 'monad compile', f'{time.monotonic() - started:.3f}s · {destination.stat().st_size} B · {destination}')
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('-o', '--output', type=Path, required=True)
    parser.add_argument('--compiler', default=os.environ.get('MONAD_BOOTSTRAP'),
                        help='actual stage-one Compiler.Driver.Cli binary')
    parser.add_argument('-S', '--assembly', action='store_true',
                        help='publish assembly instead of ELF (bootstrap still assembles)')
    parser.add_argument('--timeout', type=float, default=120)
    parser.add_argument('--ui', choices=('auto', 'plain', 'live'), default='auto')
    args = parser.parse_args()
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error('timeout must be finite and positive')
    compiler = shutil.which(args.compiler) if args.compiler else None
    console = Console(args.ui)
    if not compiler:
        console.status('BLOCKED', 'monad compile', 'set --compiler or MONAD_BOOTSTRAP')
        return 1
    return compile_file(args.source.absolute(), args.output.absolute(),
                        str(Path(compiler).resolve()), args.timeout, args.assembly, console)


if __name__ == '__main__':
    raise SystemExit(main())
