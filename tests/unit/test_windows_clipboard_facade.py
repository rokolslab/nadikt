from __future__ import annotations

import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from nadikt.domain.ports.insertion import ClipboardOutcomeCode, TargetToken
from nadikt.infrastructure.platform.windows.clipboard import WindowsClipboardTransactionAdapter
from nadikt.infrastructure.platform.windows.clipboard_facade import (
    CF_UNICODETEXT,
    WindowsClipboardFacade,
    _ClipboardClone,
    _ClipboardFormatPayload,
)


class WindowsClipboardFacadeTest(unittest.TestCase):
    def test_prepare_restore_uses_snapshot_id_and_redacts_payload(self) -> None:
        backend = FakeClipboardBackend(
            _ClipboardClone(10, (_ClipboardFormatPayload(CF_UNICODETEXT, b"SECRET\x00"),), False)
        )
        adapter = WindowsClipboardTransactionAdapter(WindowsClipboardFacade(backend))

        prepared = adapter.prepare_text(TargetToken("token"), "INSERT_SECRET")
        restored = adapter.restore_original(prepared.snapshot)

        self.assertEqual(ClipboardOutcomeCode.PREPARED, prepared.outcome)
        self.assertEqual(ClipboardOutcomeCode.RESTORED, restored.outcome)
        self.assertEqual(((_ClipboardFormatPayload(CF_UNICODETEXT, b"SECRET\x00"),),), tuple(backend.restored_payloads))
        self.assertNotIn("SECRET", repr(prepared))

    def test_unsafe_formats_fail_before_mutation(self) -> None:
        backend = FakeClipboardBackend(_ClipboardClone(10, (), True))
        adapter = WindowsClipboardTransactionAdapter(WindowsClipboardFacade(backend))

        result = adapter.prepare_text(TargetToken("token"), "INSERT_SECRET")

        self.assertEqual(ClipboardOutcomeCode.CLIPBOARD_UNSAFE, result.outcome)
        self.assertEqual(0, backend.place_count)

    def test_sequence_race_does_not_overwrite_external_clipboard(self) -> None:
        backend = FakeClipboardBackend(_ClipboardClone(10, (_ClipboardFormatPayload(CF_UNICODETEXT, b"old"),), False))
        adapter = WindowsClipboardTransactionAdapter(WindowsClipboardFacade(backend))

        prepared = adapter.prepare_text(TargetToken("token"), "INSERT_SECRET")
        backend.sequence = 99
        restored = adapter.restore_original(prepared.snapshot)

        self.assertEqual(ClipboardOutcomeCode.SEQUENCE_CHANGED, restored.outcome)
        self.assertEqual((), tuple(backend.restored_payloads))


class FakeClipboardBackend:
    def __init__(self, clone: _ClipboardClone) -> None:
        self._clone = clone
        self.sequence = clone.sequence
        self.place_count = 0
        self.restored_payloads: list[tuple[_ClipboardFormatPayload, ...]] = []

    def sequence_number(self) -> int:
        return self.sequence

    def snapshot_cloneable_formats(self) -> _ClipboardClone | None:
        return self._clone

    def place_unicode_text(self, text: str) -> bool:
        self.place_count += 1
        self.sequence += 1
        return True

    def restore_payloads(self, payloads: tuple[_ClipboardFormatPayload, ...]) -> bool:
        self.restored_payloads.append(payloads)
        self.sequence += 1
        return True


if __name__ == "__main__":
    unittest.main()
