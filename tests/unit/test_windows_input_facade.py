from __future__ import annotations

import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from nadikt.domain.ports.insertion import InputDispatchOutcomeCode, InputDispatchRequest, TargetToken
from nadikt.infrastructure.platform.windows.input import WindowsInputDispatchAdapter
from nadikt.infrastructure.platform.windows.input_facade import WindowsInputFacade


class WindowsInputFacadeTest(unittest.TestCase):
    def test_modifier_preflight_fails_closed_before_dispatch(self) -> None:
        backend = FakeInputBackend(modifier_unsafe=True)
        adapter = WindowsInputDispatchAdapter(WindowsInputFacade(backend))

        result = adapter.dispatch_text(InputDispatchRequest(TargetToken("token"), "SECRET_TEXT"))

        self.assertEqual(InputDispatchOutcomeCode.MODIFIER_UNSAFE, result.outcome)
        self.assertEqual(0, backend.paste_count)

    def test_clipboard_paste_dispatch_failure_is_unconfirmed_without_direct_fallback(self) -> None:
        backend = FakeInputBackend(paste_confirmed=False)
        adapter = WindowsInputDispatchAdapter(WindowsInputFacade(backend))

        result = adapter.dispatch_text(InputDispatchRequest(TargetToken("token"), "SECRET_TEXT"))

        self.assertEqual(InputDispatchOutcomeCode.DISPATCH_UNCONFIRMED, result.outcome)
        self.assertEqual("clipboard_paste", result.method)
        self.assertEqual(0, backend.direct_count)

    def test_direct_unicode_dispatch_requires_request_permit(self) -> None:
        backend = FakeInputBackend(paste_confirmed=False, direct_confirmed=True)
        adapter = WindowsInputDispatchAdapter(WindowsInputFacade(backend))

        result = adapter.dispatch_text(
            InputDispatchRequest(TargetToken("token"), "SECRET_TEXT", permit_direct_unicode_fallback=True)
        )

        self.assertEqual(InputDispatchOutcomeCode.DISPATCH_CONFIRMED, result.outcome)
        self.assertEqual("direct_unicode", result.method)
        self.assertEqual(1, backend.direct_count)


class FakeInputBackend:
    def __init__(self, *, modifier_unsafe: bool = False, paste_confirmed: bool = True, direct_confirmed: bool = False) -> None:
        self._modifier_unsafe = modifier_unsafe
        self._paste_confirmed = paste_confirmed
        self._direct_confirmed = direct_confirmed
        self.paste_count = 0
        self.direct_count = 0

    def unsafe_modifiers_pressed(self) -> bool:
        return self._modifier_unsafe

    def send_clipboard_paste(self) -> bool:
        self.paste_count += 1
        return self._paste_confirmed

    def send_unicode_text(self, text: str) -> bool:
        self.direct_count += 1
        return self._direct_confirmed


if __name__ == "__main__":
    unittest.main()
