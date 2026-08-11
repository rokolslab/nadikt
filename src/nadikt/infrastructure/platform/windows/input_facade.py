"""Real Windows input facade for clipboard-paste dispatch."""

from __future__ import annotations

import ctypes
import logging
import os
from typing import Protocol

from nadikt.infrastructure.platform.windows.input import InputFacade

LOGGER = logging.getLogger(__name__)
_LOG_LEVEL = os.environ.get("NADIKT_LOG_LEVEL", os.environ.get("LOG_LEVEL", "INFO")).upper()
logging.basicConfig(level=getattr(logging, _LOG_LEVEL, logging.INFO))

VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_V = 0x56
_UNSAFE_MODIFIERS = (VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN)


class _InputBackend(Protocol):
    def unsafe_modifiers_pressed(self) -> bool: ...

    def send_clipboard_paste(self) -> bool: ...

    def send_unicode_text(self, text: str) -> bool: ...


class WindowsInputFacade(InputFacade):
    """Windows input facade with fail-closed modifier preflight."""

    def __init__(self, backend: _InputBackend | None = None) -> None:
        self._backend = backend

    def modifiers_safe(self) -> bool:
        LOGGER.debug("windows_input.modifier_preflight.start", extra={"method": "get_async_key_state"})
        if self._backend is None and os.name != "nt":
            LOGGER.debug("windows_input.modifier_preflight.complete", extra={"outcome": "platform_unsupported"})
            return False
        try:
            unsafe = (self._backend or _CtypesInputBackend()).unsafe_modifiers_pressed()
        except Exception:
            LOGGER.debug("windows_input.modifier_preflight.complete", extra={"outcome": "preflight_failed"})
            return False
        LOGGER.debug(
            "windows_input.modifier_preflight.complete",
            extra={"outcome": "modifier_unsafe" if unsafe else "safe"},
        )
        return not unsafe

    def dispatch_clipboard_paste(self) -> bool:
        LOGGER.debug("windows_input.dispatch.start", extra={"method": "clipboard_paste"})
        if self._backend is None and os.name != "nt":
            LOGGER.debug("windows_input.dispatch.complete", extra={"method": "clipboard_paste", "outcome": "platform_unsupported"})
            return False
        try:
            confirmed = (self._backend or _CtypesInputBackend()).send_clipboard_paste()
        except Exception:
            LOGGER.debug("windows_input.dispatch.complete", extra={"method": "clipboard_paste", "outcome": "dispatch_failed"})
            return False
        LOGGER.debug(
            "windows_input.dispatch.complete",
            extra={"method": "clipboard_paste", "outcome": "confirmed" if confirmed else "unconfirmed"},
        )
        return confirmed

    def dispatch_direct_unicode(self, text: str) -> bool:
        LOGGER.debug("windows_input.dispatch.start", extra={"method": "direct_unicode", "text_chars": len(text)})
        if self._backend is None and os.name != "nt":
            LOGGER.debug("windows_input.dispatch.complete", extra={"method": "direct_unicode", "outcome": "platform_unsupported"})
            return False
        try:
            confirmed = (self._backend or _CtypesInputBackend()).send_unicode_text(text)
        except Exception:
            LOGGER.debug("windows_input.dispatch.complete", extra={"method": "direct_unicode", "outcome": "dispatch_failed"})
            return False
        LOGGER.debug(
            "windows_input.dispatch.complete",
            extra={"method": "direct_unicode", "outcome": "confirmed" if confirmed else "unconfirmed"},
        )
        return confirmed


class _KeyboardInput(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_ushort),
        ("wScan", ctypes.c_ushort),
        ("dwFlags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class _InputUnion(ctypes.Union):
    _fields_ = [("ki", _KeyboardInput)]


class _Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint32), ("union", _InputUnion)]


class _CtypesInputBackend:
    def __init__(self) -> None:
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)

    def unsafe_modifiers_pressed(self) -> bool:
        return any(self._user32.GetAsyncKeyState(vk) & 0x8000 for vk in _UNSAFE_MODIFIERS)

    def send_clipboard_paste(self) -> bool:
        events = (
            _key_event(VK_CONTROL, 0),
            _key_event(VK_V, 0),
            _key_event(VK_V, 0x0002),
            _key_event(VK_CONTROL, 0x0002),
        )
        return self._send(events) == len(events)

    def send_unicode_text(self, text: str) -> bool:
        events: list[_Input] = []
        for char in text:
            codepoint = ord(char)
            if codepoint > 0xFFFF:
                return False
            events.append(_unicode_event(codepoint, 0x0004))
            events.append(_unicode_event(codepoint, 0x0004 | 0x0002))
        if not events:
            return True
        return self._send(tuple(events)) == len(events)

    def _send(self, events: tuple[_Input, ...]) -> int:
        array_type = _Input * len(events)
        array = array_type(*events)
        return int(self._user32.SendInput(len(events), ctypes.byref(array), ctypes.sizeof(_Input)))


def _key_event(vk: int, flags: int) -> _Input:
    return _Input(1, _InputUnion(ki=_KeyboardInput(vk, 0, flags, 0, None)))


def _unicode_event(codepoint: int, flags: int) -> _Input:
    return _Input(1, _InputUnion(ki=_KeyboardInput(0, codepoint, flags, 0, None)))


__all__ = ["WindowsInputFacade"]
