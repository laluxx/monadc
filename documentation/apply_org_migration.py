#!/usr/bin/env python3
"""Safely retire unchanged first-party Markdown after an incremental TAR overlay.

Strict tar deltas cannot express a removal without a separate operation. This
idempotent opt-in tool verifies the original content hash and existing Org
replacement before deleting the older sources. A changed Markdown is kept.
Legacy blog posts and bundled third-party vendored sources are never deleted.
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIRST_PARTY = ('README.md', 'changelog.md', 'type-notation.md', 'type-search.md',
               'wiki-integration.md', 'blog/README.md')
# Recorded from the Cycle 3 baseline, not the converted Org files.
EXPECTED_SHA256 = {
    'README.md': '6186b1db7920d96c3f7daab82177d46eb66de1d72f1d7038b147edc5876ba90b',
    'changelog.md': 'efa7ce2584c2b0c679f074bd83f03c8a8b243e9de19506a1be12887b19093f6d',
    'type-notation.md': '676c96dc295f2b429f54340e056f258f61cca40994a6923577a2a9aa2b130089',
    'type-search.md': 'a286f42ac229c43f5145b7530b3b3a81813b68855adcd1e3d5d3e76ca591d4bd',
    'wiki-integration.md': '82738e8d78542541b51a7239bc85651146d205c5b40f48eef3c057a1174944e8',
    'blog/README.md': 'ead67b0e5316a7e200753275fe51eced8eaee231d818b68fc2752cd622f9663c',
}

def run(apply: bool = False) -> list[tuple[str,str]]:
    records=[]
    for name in FIRST_PARTY:
        old = ROOT / name
        new = old.with_suffix('.org')
        if not old.exists(): records.append((name, 'already migrated'));continue
        if old.is_symlink() or not old.is_file(): records.append((name, 'unsafe source, retained'));continue
        digest = hashlib.sha256(old.read_bytes()).hexdigest()
        if digest != EXPECTED_SHA256[name]: records.append((name, 'modified since baseline, retained'));continue
        if not new.is_file() or new.stat().st_size==0: records.append((name, 'Org replacement unavailable, retained'));continue
        if apply:
            old.unlink(); records.append((name, 'retired; Org replacement kept'))
        else: records.append((name, 'ready; dry-run'))
    return records

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Retire only verified original Markdown files')
    args=parser.parse_args()
    for path,state in run(args.apply):print(f'{path}: {state}')

if __name__=='__main__':main()
