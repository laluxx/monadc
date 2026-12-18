#!/usr/bin/env python3
"""Finalize the GNU Info React migration after a successful Vite build.

Why a cleanup step? A strict incremental TAR.GZ may only add or replace files;
ordinary tar extraction cannot express a safe deletion. The retired Info
renderer must be deleted explicitly, and only once the React bundle exists.

Run from the repository root after `cd documentation && npm install && npm run build`:
    python3 documentation/apply_cycle24_cleanup.py
Check without changes:
    python3 documentation/apply_cycle24_cleanup.py --check
"""
from __future__ import annotations

import argparse
from pathlib import Path

DOCUMENTATION = Path(__file__).resolve().parent
RETIRED = (
    'info-reader.js',
    'info-reader.css',
    'info-windows.js',
    'info-window-layout.js',
    'info-buffer-state.js',
    'info-rich-text.js',
    'info-fluent.js',
)

def bundle_ready() -> bool:
    path = DOCUMENTATION / 'assets' / 'react-shell.js'
    css = DOCUMENTATION / 'assets' / 'react-shell.css'
    if not path.is_file() or not css.is_file():
        return False
    source = path.read_text(encoding='utf-8', errors='ignore')
    return len(source) > 1500 and 'MonadReactBuild' not in source[:2000]

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Show what would be removed, without deleting anything')
    arguments = parser.parse_args()
    if not bundle_ready():
        print('React bundle not built. Run npm install && npm run build inside documentation first.')
        return 2
    remaining = [DOCUMENTATION / name for name in RETIRED if (DOCUMENTATION / name).is_file()]
    for path in remaining:
        if path.resolve().parent != DOCUMENTATION.resolve():
            raise RuntimeError(f'Unsafe cleanup target: {path}')
        print(('Would remove: ' if arguments.check else 'Removing: ') + path.name)
        if not arguments.check:
            path.unlink()
    print(f'{len(remaining)} retired GNU Info files ' + ('listed.' if arguments.check else 'removed.'))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
