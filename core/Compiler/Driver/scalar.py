#!/usr/bin/env python3
"""Compile represented scalar SSA or mixed typed CFG JSON to Linux ELF64."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from Console import Console
from StaticLink import LinkError
from ScalarFP import compile_executable
from WideVector import cli_observation, target_mode
from TypedCFG import compile_executable as compile_cfg_executable
from EffectBridge import compile_executable as compile_effect_executable
from link import atomic_publish, unique_pairs

MAX_SOURCE = 16 * 1024**2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('-o', '--output', type=Path, required=True)
    parser.add_argument('--entry', default='main')
    parser.add_argument('--feature', choices=('sse2', 'sse2-packed', 'avx', 'avx2', 'auto-vector', 'off'), default='sse2')
    parser.add_argument('--ui', choices=('auto', 'plain', 'live'), default='auto')
    parser.add_argument('--map', action='store_true')
    args = parser.parse_args()
    ui = Console(args.ui)
    label = 'monad scalar reference'
    try:
        output = args.output.resolve()
        source = args.source.resolve(strict=True)
        if output == source or (output.exists() and output.samefile(source)) or args.output.is_symlink():
            raise LinkError('output aliases input or is a symbolic link')
        with source.open('rb') as stream:
            raw = stream.read(MAX_SOURCE + 1)
        if len(raw) > MAX_SOURCE:
            raise LinkError('source too large')
        document = json.loads(raw, object_pairs_hook=unique_pairs)
        functions=document.get('functions') if isinstance(document,dict) else None
        cfg_mode=isinstance(functions,list) and any(isinstance(f,dict) and 'blocks' in f for f in functions)
        effect_mode=isinstance(document,dict) and 'effect_functions' in document
        label='monad effect SSA reference' if effect_mode else ('monad typed CFG reference' if cfg_mode else label)
        ui.progress('check effect SSA module' if effect_mode else ('check typed CFG module' if cfg_mode else 'check scalar module'),1,3)
        compile_module=compile_effect_executable if effect_mode else (compile_cfg_executable if cfg_mode else compile_executable)
        observation=cli_observation(args.feature)
        image, layout = compile_module(document, args.entry, args.feature != 'off',
                                       args.feature not in ('sse2','off'),observation)
        if observation is not None:
            ui.status('PASS','target vector mode',target_mode(observation))
        ui.progress('verified bridged ELF' if effect_mode else ('verified typed CFG ELF' if cfg_mode else 'verified scalar ELF'),2,3)
        atomic_publish(args.output, image)
        ui.status('PASS', label, f'{len(layout.placements)} functions; {len(image)} bytes')
        if args.map:
            for name, offset in layout.placements:
                print(f'{0x401000 + offset:016x} {name}')
        return 0
    except (OSError, ValueError, TypeError, RecursionError) as err:
        ui.status('FAIL', label, str(err))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
