from __future__ import annotations

import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from nadikt.domain.ports.insertion import TargetSafetyOutcome
from nadikt.infrastructure.platform.windows.uia import UiaTargetSafetyProvider
from nadikt.infrastructure.platform.windows.uia_facade import WindowsUiaFacade, _ComtypesFocusedElement


class WindowsUiaFacadeTest(unittest.TestCase):
    def test_safe_editable_target_can_be_captured_without_leaking_raw_identity(self) -> None:
        facade = WindowsUiaFacade(FakeBackend(FakeElement()), FakeIntegrityReader(True, False))
        provider = UiaTargetSafetyProvider(facade)

        result = provider.capture_current_target()
        rendered = repr(facade.focused_element_probe())

        self.assertEqual(TargetSafetyOutcome.SAFE, result.outcome)
        self.assertEqual("uia", result.provider)
        self.assertNotIn("4242", rendered)
        self.assertNotIn("secret-window", rendered)

    def test_password_or_unknown_integrity_fails_closed(self) -> None:
        password_provider = UiaTargetSafetyProvider(
            WindowsUiaFacade(FakeBackend(FakeElement(password=True)), FakeIntegrityReader(True, False))
        )
        unknown_integrity_provider = UiaTargetSafetyProvider(
            WindowsUiaFacade(FakeBackend(FakeElement()), FakeIntegrityReader(False, False))
        )

        self.assertEqual(TargetSafetyOutcome.TARGET_PROTECTED, password_provider.capture_current_target().outcome)
        self.assertEqual(TargetSafetyOutcome.TARGET_ELEVATED, unknown_integrity_provider.capture_current_target().outcome)

    def test_missing_backend_dependency_fails_closed(self) -> None:
        provider = UiaTargetSafetyProvider(WindowsUiaFacade(FailingBackend(), FakeIntegrityReader(True, False)))

        result = provider.capture_current_target()

        self.assertEqual(TargetSafetyOutcome.TARGET_UNAVAILABLE, result.outcome)
        self.assertFalse(result.safe_to_insert)

    def test_com_property_value_fallback_can_capture_target(self) -> None:
        facade = WindowsUiaFacade(FakeBackend(_ComtypesFocusedElement(FakeComPropertyElement())), FakeIntegrityReader(True, False))
        provider = UiaTargetSafetyProvider(facade)

        result = provider.capture_current_target()

        self.assertEqual(TargetSafetyOutcome.SAFE, result.outcome)


class FakeBackend:
    def __init__(self, element: FakeElement | None) -> None:
        self._element = element

    def focused_element(self) -> FakeElement | None:
        return self._element


class FailingBackend:
    def focused_element(self) -> FakeElement | None:
        raise RuntimeError("raw COM failure with secret-window")


class FakeElement:
    def __init__(self, password: bool = False) -> None:
        self._password = password

    def runtime_id_parts(self) -> tuple[int, ...]:
        return (1, 2, 4242)

    def provider_description(self) -> str:
        return "secret-window provider text"

    def is_password(self) -> bool:
        return self._password

    def is_available(self) -> bool:
        return True

    def process_id(self) -> int:
        return 4242


class FakeComPropertyElement:
    _values = {
        30000: (1, 2, 4242),
        30002: 4242,
        30010: True,
        30019: False,
        30107: "secret-window provider text",
    }

    def GetCurrentPropertyValue(self, property_id: int) -> object | None:
        return self._values.get(property_id)


class FakeIntegrityReader:
    def __init__(self, known: bool, elevated: bool) -> None:
        self._known = known
        self._elevated = elevated

    def elevation_status(self, process_id: int | None) -> tuple[bool, bool]:
        return self._known, self._elevated


if __name__ == "__main__":
    unittest.main()
