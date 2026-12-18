#!/usr/bin/env python3
"""Acquire, adapt and verify the pinned Agda 2.9.0-rc3 source manual.

Run once after installing the documentation archive on a network-connected
computer (no npm, Agda compiler or external Python packages required):

    python3 documentation/install_full_agda_manual.py

For an existing downloaded official HTML ZIP or extracted HTML directory:

    python3 documentation/install_full_agda_manual.py --archive ~/Downloads/agda-html.zip

Existing chapter edits are backed up in documentation/manual/_before_agda_import.
The command exits nonzero if ANY canonical Agda chapter is missing, or if the
verification step cannot establish content parity. It never fabricates content.
"""
from __future__ import annotations
import argparse
from pathlib import Path
import subprocess
import sys

DOCS = Path(__file__).resolve().parent


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--archive', type=Path, help='Existing Agda 2.9.0-rc3 HTML ZIP or extracted HTML directory')
    parser.add_argument('--refresh', action='store_true', help='Re-download the exact pinned upstream release')
    args = parser.parse_args(argv)
    command = [sys.executable, str(DOCS / 'sync_agda_290rc3.py'), '--replace']
    if args.archive:
        command += ['--archive', str(args.archive.expanduser())]
    if args.refresh:
        if args.archive:
            parser.error('--refresh and --archive cannot be combined')
        command += ['--refresh']
    acquired = subprocess.run(command, check=False)
    if acquired.returncode:
        print('Import was not completed. The existing local chapters were preserved.', file=sys.stderr)
        return acquired.returncode
    result = subprocess.run([sys.executable, str(DOCS / 'verify_agda_parity.py'), '--require-content'], check=False)
    if result.returncode:
        print('Agda prose parity verification failed. See the report above.', file=sys.stderr)
        return result.returncode
    print('All canonical Agda 2.9.0-rc3 chapters are now available as editable local Monad drafts.')
    print('Visit http://127.0.0.1:8000/documentation/reader.html?manual=mark%2Findex.html')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
