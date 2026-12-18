"""Small stderr-only CLI presentation; no compiler semantics."""
from __future__ import annotations

import os
import shutil
import sys
import time


class Console:
    def __init__(self, mode: str = 'auto', stream=None):
        self.stream = sys.stderr if stream is None else stream
        tty = self.stream.isatty() and os.environ.get('TERM') != 'dumb'
        self.live = mode == 'live' or (mode == 'auto' and tty)
        # Explicit plain and NO_COLOR take priority over a forced color.
        force = os.environ.get('FORCE_COLOR') or os.environ.get('CLICOLOR_FORCE')
        self.color = (mode != 'plain' and 'NO_COLOR' not in os.environ
                      and (tty or bool(force and force != '0')))
        self.started = time.monotonic()
        self.pending = False

    def write(self, message):
        print(message, file=self.stream, flush=True)

    def clear(self):
        if self.pending:
            self.stream.write('\r\x1b[2K')
            self.stream.flush()
            self.pending = False

    def progress(self, label, done, total):
        if not self.live:
            return
        width = min(24, max(8, shutil.get_terminal_size((80, 24)).columns - 48))
        filled = width * done // max(total, 1)
        bar = '=' * filled + '-' * (width - filled)
        spinner = '|/-\\'[int((time.monotonic() - self.started) * 10) % 4]
        self.stream.write(f'\r\x1b[2K {spinner} {label} [{bar}] {done}/{total}  '
                          f'{time.monotonic() - self.started:.1f}s')
        self.stream.flush()
        self.pending = True

    def status(self, status, label, detail=''):
        self.clear()
        code = {'PASS': '32', 'FAIL': '31', 'BLOCKED': '33'}.get(status, '36')
        tag = f'{status:7}'
        if self.color:
            tag = f'\x1b[1;{code}m{tag}\x1b[0m'
        self.write(f'{tag} {label}' + (f'  — {detail}' if detail else ''))

    def finish(self):
        self.clear()
