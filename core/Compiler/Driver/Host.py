"""Shared host process and Linux ELF checks for bootstrap tooling."""
from __future__ import annotations

import os
import signal
import stat
import subprocess
import time


def process(argv, cwd, timeout, tick=None):
    """No implicit shell, kill the complete process group on timeout."""
    started = time.monotonic()
    try:
        p = subprocess.Popen([str(x) for x in argv], cwd=cwd,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             start_new_session=True)
    except OSError as exc:
        return {'argv': list(map(str, argv)), 'error': str(exc),
                'seconds': time.monotonic() - started}
    def kill_group():
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    error = None
    try:
        # communicate can be retried after a timeout without losing its
        # buffered output. Keep a single absolute deadline across refreshes.
        deadline = started + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                kill_group()
                out, err = p.communicate()
                error = 'timeout'
                break
            try:
                out, err = p.communicate(timeout=min(remaining, 0.1) if tick else remaining)
                break
            except subprocess.TimeoutExpired:
                if tick:
                    tick()
    except BaseException:
        kill_group()
        p.communicate()
        raise
    result = {'argv': list(map(str, argv)), 'returncode': p.returncode,
              'stdout_hex': out.hex(), 'stdout': out.decode(errors='replace'),
              'stderr': err.decode(errors='replace'),
              'seconds': time.monotonic() - started}
    if error:
        result['error'] = error
    return result


def is_elf(path):
    try:
        if path.is_symlink() or not stat.S_ISREG(path.stat().st_mode):
            return False
        with path.open('rb') as f:
            header = f.read(64)
        return (len(header) == 64 and header[:7] == b'\x7fELF\x02\x01\x01'
                and header[16:18] in (b'\x02\x00', b'\x03\x00')
                and header[18:20] == b'\x3e\x00' and os.access(path, os.X_OK))
    except OSError:
        return False


