"""Privacy-safe UIA diagnostics for Windows focused-target capture."""

from __future__ import annotations

import json
import os
import sys
from typing import Any

from nadikt.infrastructure.platform.windows.uia_facade import WindowsUiaFacade


PROPERTY_IDS = {
    "runtime_id": 30000,
    "process_id": 30002,
    "is_enabled": 30010,
    "is_password": 30019,
    "provider_description": 30107,
}

ATTRIBUTE_NAMES = {
    "runtime_id": "CurrentRuntimeId",
    "process_id": "CurrentProcessId",
    "is_enabled": "CurrentIsEnabled",
    "is_password": "CurrentIsPassword",
    "provider_description": "CurrentProviderDescription",
}


def main() -> int:
    _status("platform", "checked", platform="windows" if sys.platform == "win32" else sys.platform)
    if os.name != "nt":
        _status("uia_backend", "failed", failure_code="platform_unsupported")
        return 2

    try:
        import comtypes.client  # type: ignore[import-not-found]
    except Exception as error:  # pragma: no cover - Windows host diagnostic.
        _status("dependency_import", "failed", module="comtypes.client", failure_code=type(error).__name__)
        return 2
    _status("dependency_import", "passed", module="comtypes.client")

    try:
        automation = comtypes.client.CreateObject("UIAutomationClient.CUIAutomation")
        element = automation.GetFocusedElement()
    except Exception as error:  # pragma: no cover - Windows host diagnostic.
        _status("focused_element", "failed", failure_code=type(error).__name__)
        return 3

    if element is None:
        _status("focused_element", "failed", failure_code="none")
        return 3
    _status("focused_element", "passed")

    for field_name in PROPERTY_IDS:
        attr = ATTRIBUTE_NAMES[field_name]
        _status(
            "uia_property",
            "checked",
            field=field_name,
            attribute_present=hasattr(element, attr),
            property_value_result=_property_value_result(element, PROPERTY_IDS[field_name]),
        )

    probe = WindowsUiaFacade().focused_element_probe()
    _status(
        "sanitized_probe",
        "checked",
        provider_kind=probe.provider_kind,
        runtime_id_known=bool(probe.runtime_id_parts),
        protection_known=probe.protection_known,
        is_password=probe.is_password,
        is_available=probe.is_available,
        integrity_level_known=probe.integrity_level_known,
        elevated=probe.elevated,
        process_marker_known=probe.process_marker != "unknown",
    )
    return 0


def _property_value_result(element: object, property_id: int) -> str:
    getter = getattr(element, "GetCurrentPropertyValue", None)
    if getter is None:
        return "getter_missing"
    try:
        value = getter(property_id)
    except Exception as error:  # pragma: no cover - Windows host diagnostic.
        return f"failed:{type(error).__name__}"
    if value is None:
        return "none"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, str):
        return "string"
    if isinstance(value, (tuple, list)):
        return "sequence"
    return type(value).__name__


def _status(status: str, outcome_code: str, **extra: Any) -> None:
    payload = {"status": status, "outcome_code": outcome_code}
    payload.update(extra)
    print(json.dumps(payload, sort_keys=True))


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["main"]
