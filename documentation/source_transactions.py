"""Transactional UTF-8 editing for Source Desk.

One save is a compare-and-swap against the bytes that the browser opened.
The optimistic revision is SHA-256; a per-file lock serializes simultaneous
requests handled by this Python process. The replacement is atomic on the
source file's filesystem. Files belonging to other programs remain outside
our lock protocol, so we also revalidate immediately before replacement.

The browser edits LF-normalized text. Reconstruct changed lines using the
file's dominant end-of-line convention, but preserve the *exact* original
endings of unchanged lines, including uncommon mixed-EOL documents.
"""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
from hashlib import sha256
from pathlib import Path
import os
import re
import stat
import tempfile
import threading


_EOL_LINE = re.compile(r"[^\r\n]*(?:\r\n|\r|\n|$)")
_REVISION = re.compile(r"[0-9a-f]{64}\Z")
_LOCK_TABLE_GUARD = threading.Lock()
_LOCK_TABLE: dict[Path, threading.Lock] = {}


class SourceTransactionError(Exception):
    """A source save cannot safely proceed."""


class SourceConflict(SourceTransactionError):
    """The source changed after the requesting editor opened it."""

    def __init__(self, latest_hash: str):
        super().__init__("This file changed since it was opened. Your edits were not discarded.")
        self.latest_hash = latest_hash


class SourceNotText(SourceTransactionError):
    """The path no longer names an editable UTF-8 file."""


@dataclass(frozen=True)
class SourceReceipt:
    sha256: str
    size: int
    changed: bool
    newline: str

    def public(self, project_path: str) -> dict[str, object]:
        return {
            "path": project_path,
            "sha256": self.sha256,
            "size": self.size,
            "saved": True,
            "changed": self.changed,
            "newline": self.newline,
        }


def _lock_for(path: Path) -> threading.Lock:
    with _LOCK_TABLE_GUARD:
        return _LOCK_TABLE.setdefault(path, threading.Lock())


def _physical_lines(text: str) -> list[tuple[str, str]]:
    """Split only at CRLF, CR and LF; Unicode paragraph separators are text."""
    if not text:
        return []
    result = []
    for match in _EOL_LINE.finditer(text):
        item = match.group()
        if not item:
            continue
        if item.endswith("\r\n"):
            result.append((item[:-2], "\r\n"))
        elif item.endswith(("\n", "\r")):
            result.append((item[:-1], item[-1:]))
        else:
            result.append((item, ""))
    return result


def _dominant_newline(lines: list[tuple[str, str]]) -> str:
    counts = {"\r\n": 0, "\n": 0, "\r": 0}
    for _, ending in lines:
        if ending:
            counts[ending] += 1
    return max(counts, key=counts.get) if any(counts.values()) else "\n"


def reconstruct_line_endings(original: str, edited: str) -> tuple[str, str]:
    """Preserve original line terminators with bounded matching complexity.

    An exact prefix/suffix scan handles most edits, including a single insert
    into thousands of identical lines, in linear time. The remaining middle
    uses SequenceMatcher only up to a bounded comparison budget; for larger
    rewrites we retain the exact prefix and suffix and apply the file's
    dominant newline to new middle lines. A source file can contain hundreds
    of thousands of lines without creating quadratic work in the HTTP thread.
    """
    old = _physical_lines(original)
    new = _physical_lines(edited)
    preferred = _dominant_newline(old)
    old_comparable = [(body, bool(eol)) for body, eol in old]
    new_comparable = [(body, bool(eol)) for body, eol in new]

    start = 0
    while (
        start < len(old) and start < len(new)
        and old_comparable[start] == new_comparable[start]
    ):
        start += 1
    end_old = len(old)
    end_new = len(new)
    while (
        end_old > start and end_new > start
        and old_comparable[end_old - 1] == new_comparable[end_new - 1]
    ):
        end_old -= 1
        end_new -= 1

    result = [body + ending for body, ending in old[:start]]
    remaining_old = end_old - start
    remaining_new = end_new - start
    if remaining_old * remaining_new > 1_000_000:
        # A deliberately bounded fallback: do not run a quadratic matcher on
        # many nearly identical source lines. Equal outer lines retain their
        # exact EOL spelling; only the rewritten middle is normalized.
        result.extend(
            body + (preferred if ending else "")
            for body, ending in new[start:end_new]
        )
    else:
        matcher = SequenceMatcher(
            a=old_comparable[start:end_old],
            b=new_comparable[start:end_new],
            autojunk=False,
        )
        for opcode, before_a, after_a, before_b, after_b in matcher.get_opcodes():
            if opcode == "equal":
                result.extend(
                    body + ending
                    for body, ending in old[start + before_a:start + after_a]
                )
            elif opcode in ("replace", "insert"):
                result.extend(
                    body + (preferred if ending else "")
                    for body, ending in new[start + before_b:start + after_b]
                )
            # Deleted lines are intentionally omitted.
    result.extend(body + ending for body, ending in old[end_old:])
    return "".join(result), {"\r\n": "crlf", "\r": "cr", "\n": "lf"}[preferred]


def _read_existing(path: Path, limit: int) -> tuple[bytes, os.stat_result]:
    """Open the actual file without following a last-component symlink."""
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags)
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise SourceNotText("Only regular UTF-8 text files may be edited.")
        if metadata.st_size > limit:
            raise SourceTransactionError("Source file exceeds the editor size limit.")
        with os.fdopen(descriptor, "rb", closefd=False) as source:
            body = source.read(limit + 1)
        if len(body) > limit:
            raise SourceTransactionError("Source file exceeds the editor size limit.")
        try:
            body.decode("utf-8")
        except UnicodeDecodeError as error:
            raise SourceNotText("Only UTF-8 text files may be edited.") from error
        if b"\0" in body:
            raise SourceNotText("Binary and media files are read-only.")
        return body, metadata
    finally:
        os.close(descriptor)


def _revalidate_before_replace(path: Path, expected: bytes, metadata: os.stat_result, limit: int) -> None:
    """Reject a path swap or external source update during preparation."""
    current, last = _read_existing(path, limit)
    if (last.st_dev, last.st_ino) != (metadata.st_dev, metadata.st_ino) or current != expected:
        raise SourceConflict(sha256(current).hexdigest())


def save_source(
    source_path: Path,
    expected_revision: str,
    edited: str,
    max_bytes: int,
) -> SourceReceipt:
    """Compare, reconstruct, and durably replace an existing source file.

    Raises SourceConflict without modifying the file on stale revisions.
    Writes occur only after UTF-8 and size checks. The temporary replacement
    lives beside the source, retaining its POSIX mode, and is unlinked on all
    error paths. The target directory is fsynced after rename where supported.
    """
    if not isinstance(expected_revision, str) or not _REVISION.fullmatch(expected_revision):
        raise SourceTransactionError("A valid 64-digit SHA-256 source revision is required.")
    if not isinstance(edited, str):
        raise SourceTransactionError("Source content must be Unicode text.")
    try:
        edited_bytes = edited.encode("utf-8")
    except UnicodeEncodeError as error:
        raise SourceTransactionError("Source text contains an invalid Unicode surrogate.") from error
    if len(edited_bytes) > max_bytes:
        raise SourceTransactionError("Source file exceeds the editor size limit.")

    source_path = Path(source_path)
    with _lock_for(source_path):
        original, metadata = _read_existing(source_path, max_bytes)
        current_revision = sha256(original).hexdigest()
        if expected_revision != current_revision:
            raise SourceConflict(current_revision)

        restored, newline = reconstruct_line_endings(original.decode("utf-8"), edited)
        replacement = restored.encode("utf-8")
        if len(replacement) > max_bytes:
            raise SourceTransactionError("Source file exceeds the editor size limit.")
        replacement_revision = sha256(replacement).hexdigest()
        if replacement == original:
            return SourceReceipt(replacement_revision, len(replacement), False, newline)

        temporary_path: str | None = None
        try:
            descriptor, temporary_path = tempfile.mkstemp(
                prefix=f".{source_path.name}.source-desk-", dir=source_path.parent
            )
            with os.fdopen(descriptor, "wb") as target:
                os.fchmod(target.fileno(), stat.S_IMODE(metadata.st_mode))
                target.write(replacement)
                target.flush()
                os.fsync(target.fileno())
            _revalidate_before_replace(source_path, original, metadata, max_bytes)
            os.replace(temporary_path, source_path)
            temporary_path = None
            if hasattr(os, "O_DIRECTORY"):
                directory_fd = os.open(source_path.parent, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
        finally:
            if temporary_path:
                try:
                    os.unlink(temporary_path)
                except FileNotFoundError:
                    pass

        return SourceReceipt(replacement_revision, len(replacement), True, newline)
