from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SRC = Path(__file__).resolve().parents[2] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from nadikt.bootstrap import build_windows_dictation_slice
from nadikt.domain.ports.asr import AsrSegmentInput
from nadikt.infrastructure.platform.windows.clipboard_facade import WindowsClipboardFacade
from nadikt.infrastructure.platform.windows.input_facade import WindowsInputFacade
from nadikt.infrastructure.platform.windows.uia_facade import WindowsUiaFacade


class WindowsDictationSliceCompositionTest(unittest.TestCase):
    def test_real_facades_are_injected_only_when_opted_in_on_windows(self) -> None:
        with patch("nadikt.bootstrap.sys.platform", "win32"):
            with patch("nadikt.bootstrap.load_local_asr_engine", return_value=FakeEngine()):
                components = build_windows_dictation_slice(object(), _warm_up_segment(), enable_real_windows_facades=True)

        service = components.insertion_service
        self.assertIsInstance(service._target_capture._facade, WindowsUiaFacade)
        self.assertIsInstance(service._clipboard._facade, WindowsClipboardFacade)
        self.assertIsInstance(service._input_dispatch._facade, WindowsInputFacade)

    def test_default_composition_keeps_fail_closed_facades(self) -> None:
        with patch("nadikt.bootstrap.load_local_asr_engine", return_value=FakeEngine()):
            components = build_windows_dictation_slice(object(), _warm_up_segment())

        service = components.insertion_service
        self.assertIsNone(service._target_capture._facade)
        self.assertIsNone(service._clipboard._facade)
        self.assertIsNone(service._input_dispatch._facade)


class FakeEngine:
    def close(self) -> None:
        return None


def _warm_up_segment() -> AsrSegmentInput:
    return AsrSegmentInput("warm-up", 0, Path("warmup.wav"), 0.0, 1.0, "ru-coding", "warm-up.v1")


if __name__ == "__main__":
    unittest.main()
