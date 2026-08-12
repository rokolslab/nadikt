"""Privacy-safe diagnostics for the controlled Windows dictation slice."""

from __future__ import annotations

import argparse
import importlib
import json
import os
import platform
import sys
from pathlib import Path
from typing import Any

from nadikt.domain.ports.asr import AsrBackend, AsrEngineError, AsrSegmentInput
from nadikt.infrastructure.model_packages import ModelPackageValidationError, validate_model_package_binding


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    backend = AsrBackend(args.backend)
    _status(
        "python_environment",
        "checked",
        python_version=platform.python_version(),
        platform="windows" if sys.platform == "win32" else sys.platform,
        is_venv=sys.prefix != sys.base_prefix,
    )
    _check_imports(backend)
    try:
        binding = validate_model_package_binding(
            inventory_path=Path(args.inventory),
            package_id=args.package_id,
            candidate_id=args.candidate_id,
            backend=backend,
        )
    except ModelPackageValidationError as error:
        _status(
            "package_validation",
            "failed",
            failure_code=error.failure.code.value,
            phase=error.failure.phase,
            package_id=args.package_id,
            candidate_id=args.candidate_id,
            backend=backend.value,
        )
        return 2
    _status("package_validation", "passed", package_id=binding.package_id, candidate_id=binding.candidate_id, backend=binding.backend.value)

    if args.skip_model_load:
        _status("model_load", "skipped")
        return 0

    try:
        from nadikt.bootstrap import load_local_asr_engine

        engine = load_local_asr_engine(
            binding,
            AsrSegmentInput(
                sample_id="diagnostic-warm-up",
                segment_id=0,
                audio_path=Path(args.warm_up_audio_file),
                start_seconds=0.0,
                end_seconds=args.warm_up_duration_seconds,
                language_profile=args.language_profile,
                segmentation_policy_id="diagnostic-warm-up.v1",
            ),
        )
    except AsrEngineError as error:
        _status("model_load", "failed", failure_code=error.failure.code.value, phase=error.failure.phase)
        return 3
    except Exception as error:  # pragma: no cover - host dependency diagnostics.
        _status("model_load", "failed", failure_code=type(error).__name__, phase="unexpected")
        return 3
    try:
        _status("model_load", "passed")
        return 0
    finally:
        try:
            engine.close()
        except Exception:
            _status("model_close", "failed")


def _check_imports(backend: AsrBackend) -> None:
    modules = ["sounddevice", "comtypes"]
    if backend == AsrBackend.FASTER_WHISPER:
        modules.extend(["faster_whisper", "ctranslate2", "requests", "av", "tokenizers", "huggingface_hub"])
    elif backend == AsrBackend.GIGAAM:
        modules.extend(["gigaam", "torch"])
    for module_name in modules:
        try:
            module = importlib.import_module(module_name)
        except Exception as error:  # pragma: no cover - host dependency diagnostics.
            _status("dependency_import", "failed", module=module_name, failure_code=type(error).__name__)
            continue
        _status("dependency_import", "passed", module=module_name, version=str(getattr(module, "__version__", "unknown")))


def _status(status: str, outcome_code: str, **extra: Any) -> None:
    payload = {"status": status, "outcome_code": outcome_code}
    payload.update(extra)
    print(json.dumps(payload, sort_keys=True))


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run privacy-safe Windows dictation readiness diagnostics.")
    parser.add_argument("--inventory", required=True)
    parser.add_argument("--package-id", required=True)
    parser.add_argument("--candidate-id", required=True)
    parser.add_argument("--backend", required=True, choices=[backend.value for backend in AsrBackend])
    parser.add_argument("--warm-up-audio-file", required=True)
    parser.add_argument("--warm-up-duration-seconds", type=float, default=1.0)
    parser.add_argument("--language-profile", default="ru-coding")
    parser.add_argument("--skip-model-load", action="store_true")
    return parser.parse_args(argv)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))


__all__ = ["main"]
