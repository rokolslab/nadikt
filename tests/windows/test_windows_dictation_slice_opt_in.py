from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from nadikt.domain.ports.asr import AsrBackend, AsrSegmentInput
from nadikt.infrastructure.model_packages import ModelPackageValidationError, validate_model_package_binding
from nadikt.bootstrap import build_windows_dictation_slice

_REQUIRED_CONFIG = [
    "NADIKT_WINDOWS_SLICE_INVENTORY",
    "NADIKT_WINDOWS_SLICE_PACKAGE_ID",
    "NADIKT_WINDOWS_SLICE_CANDIDATE_ID",
    "NADIKT_WINDOWS_SLICE_BACKEND",
    "NADIKT_WINDOWS_SLICE_WARMUP_AUDIO",
]


class WindowsDictationSliceOptInTest(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("NADIKT_WINDOWS_SLICE_TESTS") == "1", "Windows slice real checks are opt-in")
    def test_required_real_asset_configuration_is_present_when_enabled(self) -> None:
        missing = [name for name in _REQUIRED_CONFIG if not os.environ.get(name)]
        self.assertFalse(missing, f"missing opt-in Windows slice config: {missing}")

    @unittest.skipUnless(os.environ.get("NADIKT_WINDOWS_SLICE_TESTS") == "1", "Windows slice real checks are opt-in")
    def test_windows_platform_and_optional_import_prerequisites(self) -> None:
        self.assertEqual("win32", sys.platform, "FAIL: windows_platform_required")
        missing = []
        for module_name in ("sounddevice", "comtypes.client"):
            try:
                __import__(module_name)
            except Exception:
                missing.append(module_name)
        self.assertFalse(missing, f"FAIL: missing_optional_dependencies:{','.join(missing)}")

    @unittest.skipUnless(os.environ.get("NADIKT_WINDOWS_SLICE_TESTS") == "1", "Windows slice real checks are opt-in")
    def test_local_model_package_preflight_is_valid(self) -> None:
        _require_config()
        try:
            binding = validate_model_package_binding(
                inventory_path=Path(os.environ["NADIKT_WINDOWS_SLICE_INVENTORY"]),
                package_id=os.environ["NADIKT_WINDOWS_SLICE_PACKAGE_ID"],
                candidate_id=os.environ["NADIKT_WINDOWS_SLICE_CANDIDATE_ID"],
                backend=AsrBackend(os.environ["NADIKT_WINDOWS_SLICE_BACKEND"]),
            )
        except ModelPackageValidationError as exc:
            self.fail(f"FAIL: asr_package:{exc.failure.code.value}:{exc.failure.phase}")
        self.assertEqual(os.environ["NADIKT_WINDOWS_SLICE_PACKAGE_ID"], binding.package_id)

    @unittest.skipUnless(os.environ.get("NADIKT_WINDOWS_SLICE_TESTS") == "1", "Windows slice real checks are opt-in")
    def test_real_facade_opt_in_composition_probe_requires_second_flag_for_manual_run(self) -> None:
        _require_config()
        if os.environ.get("NADIKT_WINDOWS_SLICE_REAL_RUN") != "1":
            self.skipTest("manual destructive dictation run requires NADIKT_WINDOWS_SLICE_REAL_RUN=1")
        binding = validate_model_package_binding(
            inventory_path=Path(os.environ["NADIKT_WINDOWS_SLICE_INVENTORY"]),
            package_id=os.environ["NADIKT_WINDOWS_SLICE_PACKAGE_ID"],
            candidate_id=os.environ["NADIKT_WINDOWS_SLICE_CANDIDATE_ID"],
            backend=AsrBackend(os.environ["NADIKT_WINDOWS_SLICE_BACKEND"]),
        )
        components = build_windows_dictation_slice(
            binding,
            AsrSegmentInput("warm-up-non-scored", 0, Path(os.environ["NADIKT_WINDOWS_SLICE_WARMUP_AUDIO"]), 0.0, 1.0, "ru-coding", "warm-up-non-scored.v1"),
            enable_real_windows_facades=True,
        )
        self.assertIsNotNone(components.pipeline)


def _require_config() -> None:
    missing = [name for name in _REQUIRED_CONFIG if not os.environ.get(name)]
    if missing:
        raise AssertionError(f"FAIL: missing_config:{','.join(missing)}")


if __name__ == "__main__":
    unittest.main()
