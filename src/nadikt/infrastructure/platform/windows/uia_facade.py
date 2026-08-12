"""Windows UI Automation facade for focused-target safety probes.

This module keeps raw COM objects, handles, process IDs and provider strings
inside the Windows adapter boundary. Public probe data is intentionally reduced
to allowlisted safety facts consumed by :mod:`nadikt.infrastructure.platform.windows.uia`.
"""

from __future__ import annotations

import ctypes
import hashlib
import logging
import os
from typing import Protocol

from nadikt.infrastructure.platform.windows.uia import UiaElementProbe, UiaFacade

LOGGER = logging.getLogger(__name__)
_LOG_LEVEL = os.environ.get("NADIKT_LOG_LEVEL", os.environ.get("LOG_LEVEL", "INFO")).upper()
logging.basicConfig(level=getattr(logging, _LOG_LEVEL, logging.INFO))


class _FocusedElement(Protocol):
    def runtime_id_parts(self) -> tuple[int, ...]: ...

    def provider_description(self) -> str | None: ...

    def is_password(self) -> bool: ...

    def is_available(self) -> bool: ...

    def process_id(self) -> int | None: ...


class _UiaBackend(Protocol):
    def focused_element(self) -> _FocusedElement | None: ...


class _ProcessIntegrityReader(Protocol):
    def elevation_status(self, process_id: int | None) -> tuple[bool, bool]: ...


class WindowsUiaFacade(UiaFacade):
    """Real Windows UIA facade with fail-closed platform/dependency guards."""

    def __init__(
        self,
        backend: _UiaBackend | None = None,
        integrity_reader: _ProcessIntegrityReader | None = None,
    ) -> None:
        self._backend = backend
        self._integrity_reader = integrity_reader or _WindowsProcessIntegrityReader()

    def focused_element_probe(self) -> UiaElementProbe:
        LOGGER.debug("windows_uia.probe.start", extra={"provider_category": "uia"})
        if self._backend is None and os.name != "nt":
            LOGGER.debug(
                "windows_uia.probe.complete",
                extra={"outcome": "platform_unsupported", "provider_category": "unavailable"},
            )
            return _unavailable_probe()

        try:
            backend = self._backend or _ComtypesUiaBackend()
            element = backend.focused_element()
        except Exception:
            LOGGER.debug(
                "windows_uia.probe.complete",
                extra={"outcome": "probe_failed", "provider_category": "unavailable"},
            )
            return _unavailable_probe()

        if element is None:
            LOGGER.debug(
                "windows_uia.probe.complete",
                extra={"outcome": "no_focused_element", "provider_category": "unavailable"},
            )
            return _unavailable_probe()

        runtime_id_parts = _safe_tuple(element.runtime_id_parts)
        provider_kind = _provider_kind(_safe_value(element.provider_description))
        protection_known, is_password = _safe_bool(element.is_password)
        availability_known, is_available = _safe_bool(element.is_available)
        process_id = _safe_value(element.process_id)
        integrity_level_known, elevated = self._integrity_reader.elevation_status(process_id)

        probe = UiaElementProbe(
            runtime_id_parts=runtime_id_parts,
            provider_kind=provider_kind,
            protection_known=protection_known,
            is_password=is_password,
            is_available=availability_known and is_available,
            integrity_level_known=integrity_level_known,
            elevated=elevated,
            process_marker=_process_marker(process_id),
        )
        LOGGER.debug(
            "windows_uia.probe.complete",
            extra={
                "outcome": "probe_ready",
                "provider_category": provider_kind,
                "protection_known": protection_known,
                "integrity_level_known": integrity_level_known,
                "elevated": elevated,
            },
        )
        return probe


class _ComtypesUiaBackend:
    def __init__(self) -> None:
        import comtypes.client  # type: ignore[import-not-found]

        self._automation = comtypes.client.CreateObject("UIAutomationClient.CUIAutomation")

    def focused_element(self) -> _FocusedElement | None:
        element = self._automation.GetFocusedElement()
        if element is None:
            return None
        return _ComtypesFocusedElement(element)


class _ComtypesFocusedElement:
    def __init__(self, element: object) -> None:
        self._element = element

    def runtime_id_parts(self) -> tuple[int, ...]:
        value = _current_property(self._element, "CurrentRuntimeId", 30000)
        return tuple(int(part) for part in value)

    def provider_description(self) -> str | None:
        value = _current_property(self._element, "CurrentProviderDescription", 30107)
        return str(value) if value else None

    def is_password(self) -> bool:
        return bool(_current_property(self._element, "CurrentIsPassword", 30019))

    def is_available(self) -> bool:
        return bool(_current_property(self._element, "CurrentIsEnabled", 30010))

    def process_id(self) -> int | None:
        value = _current_property(self._element, "CurrentProcessId", 30002)
        return int(value) if value else None


class _WindowsProcessIntegrityReader:
    def elevation_status(self, process_id: int | None) -> tuple[bool, bool]:
        if os.name != "nt" or not process_id:
            return False, False

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        process_handle = kernel32.OpenProcess(0x1000, False, int(process_id))
        if not process_handle:
            return False, False
        token_handle = ctypes.c_void_p()
        try:
            if not advapi32.OpenProcessToken(process_handle, 0x0008, ctypes.byref(token_handle)):
                return False, False
            elevation = ctypes.c_uint32()
            returned = ctypes.c_uint32()
            ok = advapi32.GetTokenInformation(
                token_handle,
                20,
                ctypes.byref(elevation),
                ctypes.sizeof(elevation),
                ctypes.byref(returned),
            )
            if not ok:
                return False, False
            return True, bool(elevation.value)
        finally:
            if token_handle.value:
                kernel32.CloseHandle(token_handle)
            kernel32.CloseHandle(process_handle)


def _unavailable_probe() -> UiaElementProbe:
    return UiaElementProbe((), "unavailable", False, False, False, False, False, "unknown")


def _safe_tuple(reader: object) -> tuple[int, ...]:
    try:
        value = reader()
        return tuple(int(part) for part in value)
    except Exception:
        return ()


def _safe_value(reader: object) -> object | None:
    try:
        return reader()
    except Exception:
        return None


def _safe_bool(reader: object) -> tuple[bool, bool]:
    try:
        return True, bool(reader())
    except Exception:
        return False, False


def _current_property(element: object, attribute_name: str, property_id: int) -> object | None:
    value = getattr(element, attribute_name, None)
    if value is not None:
        return value
    getter = getattr(element, "GetCurrentPropertyValue", None)
    if getter is None:
        return None
    return getter(property_id)


def _provider_kind(provider_description: object | None) -> str:
    if not provider_description:
        return "unknown"
    return "uia"


def _process_marker(process_id: object | None) -> str:
    if not process_id:
        return "unknown"
    material = str(process_id).encode("utf-8")
    return hashlib.sha256(material).hexdigest()[:16]


__all__ = ["WindowsUiaFacade"]
