"""Real Windows clipboard facade for safe text insertion transactions."""

from __future__ import annotations

import ctypes
import logging
import os
import time
import uuid
from dataclasses import dataclass
from typing import Protocol

from nadikt.domain.ports.insertion import ClipboardOutcomeCode
from nadikt.infrastructure.platform.windows.clipboard import ClipboardFacade, ClipboardSafeSnapshot

LOGGER = logging.getLogger(__name__)
_LOG_LEVEL = os.environ.get("NADIKT_LOG_LEVEL", os.environ.get("LOG_LEVEL", "INFO")).upper()
logging.basicConfig(level=getattr(logging, _LOG_LEVEL, logging.INFO))

CF_TEXT = 1
CF_OEMTEXT = 7
CF_UNICODETEXT = 13
CF_LOCALE = 16
_CLONEABLE_FORMATS = frozenset({CF_TEXT, CF_OEMTEXT, CF_UNICODETEXT, CF_LOCALE})


@dataclass(frozen=True)
class _ClipboardFormatPayload:
    format_id: int
    data: bytes


@dataclass(frozen=True)
class _ClipboardClone:
    sequence: int
    payloads: tuple[_ClipboardFormatPayload, ...]
    has_private_or_delayed_formats: bool


@dataclass
class _StoredSnapshot:
    clone: _ClipboardClone
    prepared_sequence: int | None = None
    committed: bool = False


class _ClipboardBackend(Protocol):
    def sequence_number(self) -> int: ...

    def snapshot_cloneable_formats(self) -> _ClipboardClone | None: ...

    def place_unicode_text(self, text: str) -> bool: ...

    def restore_payloads(self, payloads: tuple[_ClipboardFormatPayload, ...]) -> bool: ...


class WindowsClipboardFacade(ClipboardFacade):
    """Clipboard facade that never exposes clipboard payloads outside itself."""

    def __init__(self, backend: _ClipboardBackend | None = None) -> None:
        self._backend = backend
        self._snapshots: dict[str, _StoredSnapshot] = {}

    def snapshot_if_safe(self) -> ClipboardSafeSnapshot | None:
        LOGGER.debug("windows_clipboard.snapshot.start", extra={"sequence_category": "before_prepare"})
        if self._backend is None and os.name != "nt":
            LOGGER.debug("windows_clipboard.snapshot.complete", extra={"outcome": "platform_unsupported"})
            return None
        try:
            clone = (self._backend or _CtypesClipboardBackend()).snapshot_cloneable_formats()
        except Exception:
            LOGGER.debug("windows_clipboard.snapshot.complete", extra={"outcome": "snapshot_failed"})
            return None
        if clone is None or clone.has_private_or_delayed_formats:
            LOGGER.debug("windows_clipboard.snapshot.complete", extra={"outcome": "clipboard_unsafe"})
            return None

        snapshot_id = uuid.uuid4().hex
        self._snapshots[snapshot_id] = _StoredSnapshot(clone)
        LOGGER.debug(
            "windows_clipboard.snapshot.complete",
            extra={"outcome": "snapshot_ready", "format_count": len(clone.payloads), "sequence_category": "captured"},
        )
        return ClipboardSafeSnapshot(len(clone.payloads), False, snapshot_id)

    def place_unicode_text(self, text: str) -> bool:
        LOGGER.debug("windows_clipboard.prepare.start", extra={"text_chars": len(text)})
        try:
            backend = self._backend or _CtypesClipboardBackend()
            placed = backend.place_unicode_text(text)
            prepared_sequence = backend.sequence_number() if placed else None
        except Exception:
            LOGGER.debug("windows_clipboard.prepare.complete", extra={"outcome": "prepare_failed"})
            return False
        if placed:
            for stored in self._snapshots.values():
                if stored.prepared_sequence is None:
                    stored.prepared_sequence = prepared_sequence
        LOGGER.debug("windows_clipboard.prepare.complete", extra={"outcome": "prepared" if placed else "prepare_failed"})
        return placed

    def commit(self, snapshot_id: str) -> bool:
        LOGGER.debug("windows_clipboard.commit.start", extra={"snapshot": "<opaque>"})
        stored = self._snapshots.get(snapshot_id)
        if stored is None or stored.prepared_sequence is None:
            LOGGER.debug("windows_clipboard.commit.complete", extra={"outcome": "snapshot_missing"})
            return False
        stored.committed = True
        LOGGER.debug("windows_clipboard.commit.complete", extra={"outcome": "committed"})
        return True

    def restore(self, snapshot_id: str) -> ClipboardOutcomeCode:
        LOGGER.debug("windows_clipboard.restore.start", extra={"snapshot": "<opaque>"})
        stored = self._snapshots.get(snapshot_id)
        if stored is None or stored.prepared_sequence is None:
            return ClipboardOutcomeCode.RESTORE_FAILED
        try:
            backend = self._backend or _CtypesClipboardBackend()
            if backend.sequence_number() != stored.prepared_sequence:
                LOGGER.debug("windows_clipboard.restore.complete", extra={"outcome": "sequence_changed"})
                return ClipboardOutcomeCode.SEQUENCE_CHANGED
            restored = backend.restore_payloads(stored.clone.payloads)
        except Exception:
            LOGGER.debug("windows_clipboard.restore.complete", extra={"outcome": "restore_failed"})
            return ClipboardOutcomeCode.RESTORE_FAILED
        if not restored:
            LOGGER.debug("windows_clipboard.restore.complete", extra={"outcome": "restore_failed"})
            return ClipboardOutcomeCode.RESTORE_FAILED
        self._snapshots.pop(snapshot_id, None)
        LOGGER.debug("windows_clipboard.restore.complete", extra={"outcome": "restored"})
        return ClipboardOutcomeCode.RESTORED

    def discard(self, snapshot_id: str) -> bool:
        LOGGER.debug("windows_clipboard.discard.start", extra={"snapshot": "<opaque>"})
        discarded = self._snapshots.pop(snapshot_id, None) is not None
        LOGGER.debug("windows_clipboard.discard.complete", extra={"outcome": "discarded" if discarded else "missing"})
        return discarded


class _CtypesClipboardBackend:
    def __init__(self) -> None:
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    def sequence_number(self) -> int:
        return int(self._user32.GetClipboardSequenceNumber())

    def snapshot_cloneable_formats(self) -> _ClipboardClone | None:
        if not self._open_clipboard():
            return None
        payloads: list[_ClipboardFormatPayload] = []
        has_unsafe = False
        try:
            format_id = 0
            while True:
                format_id = int(self._user32.EnumClipboardFormats(format_id))
                if format_id == 0:
                    break
                if _is_unsafe_format(format_id):
                    has_unsafe = True
                    break
                handle = self._user32.GetClipboardData(format_id)
                if not handle:
                    has_unsafe = True
                    break
                data = self._clone_global_handle(handle)
                if data is None:
                    has_unsafe = True
                    break
                payloads.append(_ClipboardFormatPayload(format_id, data))
            return _ClipboardClone(self.sequence_number(), tuple(payloads), has_unsafe)
        finally:
            self._user32.CloseClipboard()

    def place_unicode_text(self, text: str) -> bool:
        data = text.encode("utf-16-le") + b"\x00\x00"
        return self._replace_clipboard((_ClipboardFormatPayload(CF_UNICODETEXT, data),))

    def restore_payloads(self, payloads: tuple[_ClipboardFormatPayload, ...]) -> bool:
        return self._replace_clipboard(payloads)

    def _replace_clipboard(self, payloads: tuple[_ClipboardFormatPayload, ...]) -> bool:
        if not self._open_clipboard():
            return False
        allocated: list[int] = []
        try:
            if not self._user32.EmptyClipboard():
                return False
            for payload in payloads:
                handle = self._alloc_moveable(payload.data)
                if not handle:
                    return False
                allocated.append(handle)
                if not self._user32.SetClipboardData(payload.format_id, handle):
                    return False
                allocated.remove(handle)
            return True
        finally:
            for handle in allocated:
                self._kernel32.GlobalFree(handle)
            self._user32.CloseClipboard()

    def _open_clipboard(self) -> bool:
        for _ in range(5):
            if self._user32.OpenClipboard(None):
                return True
            time.sleep(0.02)
        return False

    def _clone_global_handle(self, handle: int) -> bytes | None:
        size = int(self._kernel32.GlobalSize(handle))
        if size < 0:
            return None
        pointer = self._kernel32.GlobalLock(handle)
        if not pointer and size:
            return None
        try:
            return ctypes.string_at(pointer, size) if size else b""
        finally:
            self._kernel32.GlobalUnlock(handle)

    def _alloc_moveable(self, data: bytes) -> int:
        handle = self._kernel32.GlobalAlloc(0x0002, len(data))
        if not handle:
            return 0
        pointer = self._kernel32.GlobalLock(handle)
        if not pointer and data:
            self._kernel32.GlobalFree(handle)
            return 0
        try:
            ctypes.memmove(pointer, data, len(data))
            return int(handle)
        finally:
            self._kernel32.GlobalUnlock(handle)


def _is_unsafe_format(format_id: int) -> bool:
    return format_id not in _CLONEABLE_FORMATS or 0x0200 <= format_id <= 0x02FF


__all__ = ["WindowsClipboardFacade"]
