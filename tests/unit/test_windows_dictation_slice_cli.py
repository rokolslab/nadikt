from __future__ import annotations

import sys
import unittest
import json
from dataclasses import dataclass
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

SRC = Path(__file__).resolve().parents[2] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from nadikt.application.services import TextInsertionResult
from nadikt.presentation.cli import windows_dictation_slice


class WindowsDictationSliceCliTest(unittest.TestCase):
    def test_cli_closes_asr_engine_when_pipeline_raises_after_load(self) -> None:
        engine = FakeEngine()
        components = FakeComponents(FakeInsertionService(), FakeFailingPipeline(), engine)

        with redirect_stdout(StringIO()):
            with patch.object(windows_dictation_slice, "validate_model_package_binding", return_value=FakeBinding()):
                with patch.object(windows_dictation_slice, "build_windows_dictation_slice", return_value=components):
                    exit_code = windows_dictation_slice.main(
                        [
                            "--inventory",
                            "private-inventory.json",
                            "--package-id",
                            "pkg",
                            "--candidate-id",
                            "candidate",
                            "--backend",
                            "faster-whisper",
                            "--warm-up-audio-file",
                            "private-warmup.wav",
                        ]
                    )

        self.assertEqual(1, exit_code)
        self.assertEqual(1, engine.close_count)

    def test_cli_passes_real_facade_opt_in_from_env(self) -> None:
        engine = FakeEngine()
        components = FakeComponents(FakeInsertionService(), FakeSuccessfulPipeline(), engine)

        with redirect_stdout(StringIO()):
            with patch.dict(windows_dictation_slice.os.environ, {"NADIKT_ENABLE_REAL_WINDOWS_FACADES": "1"}):
                with patch.object(windows_dictation_slice, "validate_model_package_binding", return_value=FakeBinding()):
                    with patch.object(windows_dictation_slice, "build_windows_dictation_slice", return_value=components) as build:
                        exit_code = windows_dictation_slice.main(
                            [
                                "--inventory",
                                "private-inventory.json",
                                "--package-id",
                                "pkg",
                                "--candidate-id",
                                "candidate",
                                "--backend",
                                "faster-whisper",
                                "--warm-up-audio-file",
                                "private-warmup.wav",
                            ]
                        )

        self.assertEqual(0, exit_code)
        self.assertTrue(build.call_args.kwargs["enable_real_windows_facades"])

    def test_cli_prints_safe_machine_readable_statuses(self) -> None:
        engine = FakeEngine()
        components = FakeComponents(FakeInsertionService(), FakeSuccessfulPipeline(), engine)
        output = StringIO()

        with redirect_stdout(output):
            with patch.object(windows_dictation_slice, "validate_model_package_binding", return_value=FakeBinding()):
                with patch.object(windows_dictation_slice, "build_windows_dictation_slice", return_value=components):
                    exit_code = windows_dictation_slice.main(
                        [
                            "--inventory",
                            "private-inventory.json",
                            "--package-id",
                            "pkg",
                            "--candidate-id",
                            "candidate",
                            "--backend",
                            "faster-whisper",
                            "--warm-up-audio-file",
                            "private-warmup.wav",
                        ]
                    )

        statuses = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(0, exit_code)
        self.assertEqual(["capability_readiness", "target_capture", "dictation_outcome"], [item["status"] for item in statuses])
        rendered = output.getvalue()
        self.assertNotIn("private-inventory", rendered)
        self.assertNotIn("private-warmup", rendered)
        self.assertNotIn("SECRET", rendered)

    def test_cli_prints_target_capture_wait_status_when_delay_requested(self) -> None:
        engine = FakeEngine()
        components = FakeComponents(FakeInsertionService(), FakeSuccessfulPipeline(), engine)
        output = StringIO()

        with redirect_stdout(output):
            with patch.object(windows_dictation_slice.time, "sleep") as sleep:
                with patch.object(windows_dictation_slice, "validate_model_package_binding", return_value=FakeBinding()):
                    with patch.object(windows_dictation_slice, "build_windows_dictation_slice", return_value=components):
                        exit_code = windows_dictation_slice.main(
                            [
                                "--inventory",
                                "private-inventory.json",
                                "--package-id",
                                "pkg",
                                "--candidate-id",
                                "candidate",
                                "--backend",
                                "faster-whisper",
                                "--warm-up-audio-file",
                                "private-warmup.wav",
                                "--target-capture-delay-seconds",
                                "3",
                            ]
                        )

        statuses = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(0, exit_code)
        self.assertEqual("target_capture_wait", statuses[1]["status"])
        self.assertEqual("waiting_for_operator_focus", statuses[1]["outcome_code"])
        sleep.assert_called_once_with(3.0)


@dataclass(frozen=True)
class FakeComponents:
    insertion_service: "FakeInsertionService"
    pipeline: "FakeFailingPipeline"
    asr_engine: "FakeEngine"


class FakeInsertionService:
    has_pending_clipboard_restore = False

    def capture_target(self) -> TextInsertionResult:
        return TextInsertionResult(True, "safe")


class FakeFailingPipeline:
    def run_once(self, options: object) -> object:
        raise RuntimeError("synthetic pipeline failure")


class FakeSuccessfulPipeline:
    def run_once(self, options: object) -> object:
        return FakePipelineOutcome()


@dataclass(frozen=True)
class FakeStatus:
    value: str = "completed"


@dataclass(frozen=True)
class FakePipelineOutcome:
    status: FakeStatus = FakeStatus()
    outcome_code: str = "committed"
    retained_result: bool = False
    retained_text_chars: int = 0
    segment_count: int = 1
    audio_level_status: str = "normal"


class FakeEngine:
    def __init__(self) -> None:
        self.close_count = 0

    def close(self) -> None:
        self.close_count += 1


@dataclass(frozen=True)
class FakeBackend:
    value: str = "faster-whisper"


class FakeBinding:
    package_id = "pkg"
    candidate_id = "candidate"
    backend = FakeBackend()


if __name__ == "__main__":
    unittest.main()
