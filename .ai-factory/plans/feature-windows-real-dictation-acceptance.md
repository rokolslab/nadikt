# Implementation Plan: Windows Real Dictation Acceptance

Branch: `feature/windows-real-dictation-acceptance`
Created: 2026-08-11

## Original Request
feature/windows-real-dictation-acceptance
Цель плана:
Получить первый подтверждённый manual PASS сценарий диктовки на реальной Windows-системе: bounded mic capture → local ASR → normalization → safe insertion в активное окно, без UI/tray/hotkey/installer.

## Settings
- Testing: yes
- Logging: verbose
- Docs: yes

## Roadmap Linkage
Milestone: "Ранний Windows vertical slice"
Rationale: Эта ветка должна снять главный blocker: подтвердить controlled Windows dictation pass на реальном Windows host до разработки desktop shell.

## Goal
Получить первый подтверждённый manual PASS сценарий: оператор открывает безопасное поле ввода на Windows, запускает CLI harness, Nadikt записывает bounded microphone segment, распознаёт его локальным ASR backend, нормализует текст и безопасно вставляет результат в тот же target.

## Non-Goals
- Не делать PySide6 UI, tray, overlay, global hotkey, settings, installer или packaging.
- Не выбирать финального ASR winner по этой ветке.
- Не добавлять cloud ASR, telemetry, automatic model download или network fallback.
- Не коммитить model weights, private manifests, private audio или transcript samples.

## Acceptance Gate
- `python3 -m compileall -q src/nadikt` проходит.
- `python3 -m unittest discover -s tests` проходит.
- На Windows host выполнен controlled CLI run с validated local model package.
- Acceptance ASR package preflight проходит до загрузки SDK: private inventory/sidecar contract согласован с runtime validation и docs.
- `docs/research/windows_dictation_slice_acceptance.md` обновлён минимум для baseline rows: `WDS-001`, `WDS-014`, `WDS-016`, `WDS-021`, `WDS-022`, `WDS-023`, `WDS-025` как `PASS`, `FAIL` или explicit blocker с privacy-safe evidence.
- В acceptance evidence нет transcript text, audio paths, clipboard contents, window titles, process names, filenames, handles, PIDs, local model paths, usernames или private asset locations.

## Commit Plan
- **Commit 1** (after tasks 1-4): `feat: add real windows platform facades and package preflight`
- **Commit 2** (after tasks 5-7): `feat: wire controlled windows dictation acceptance run`
- **Commit 3** (after tasks 8-10): `test: cover windows acceptance safety paths`
- **Commit 4** (after tasks 11-12): `docs: record windows dictation acceptance procedure`

## Tasks

### Phase 1: Real Windows Platform Facades
- [x] Task 1: Implement real UIA focused-target facade behind the existing `UiaFacade` protocol.
  - Deliverable: add a Windows-only facade module, likely `src/nadikt/infrastructure/platform/windows/uia_facade.py`, that returns sanitized `UiaElementProbe` for the focused element and never exposes raw HWND/PID/process/window title outside the facade boundary.
  - Expected behavior: normal editable text targets can produce `TargetSafetyOutcome.SAFE`; password/protected, unknown, unavailable and elevated targets fail closed through existing outcomes.
  - Files: `src/nadikt/infrastructure/platform/windows/uia.py`, `src/nadikt/infrastructure/platform/windows/target.py`, new `src/nadikt/infrastructure/platform/windows/uia_facade.py`, `tests/unit/` or `tests/windows/` fake-backed coverage.
  - Dependency notes: Windows API imports must be lazy/platform-guarded so Linux/WSL `compileall` and unit tests keep passing.
  - Logging requirements: DEBUG for probe start/complete and outcome category only; log provider category/protection_known/elevated outcome, but never HWND, PID, process name, window title, automation ID or raw COM repr.

- [x] Task 2: Implement real clipboard transaction facade behind `ClipboardFacade`.
  - Deliverable: add a Windows-only facade module, likely `src/nadikt/infrastructure/platform/windows/clipboard_facade.py`, that snapshots cloneable clipboard formats, places Unicode text for paste, commits successful transaction, restores/discards retained original and detects sequence races.
  - Expected behavior: Unicode text clipboard can restore; unsafe private/delayed/unknown formats fail before mutation; external clipboard sequence changes do not overwrite newer external content.
  - Files: `src/nadikt/infrastructure/platform/windows/clipboard.py`, new `src/nadikt/infrastructure/platform/windows/clipboard_facade.py`, `tests/unit/test_insertion_service.py`, new fake-backed tests for sequence race/unsafe formats.
  - Dependency notes: Windows API imports must be lazy/platform-guarded so importing the package outside Windows remains safe.
  - Logging requirements: DEBUG for snapshot/prepare/commit/restore/discard outcomes with format_count and sequence category only; never log clipboard payload, filenames, format payload bytes or private format names.

- [x] Task 3: Implement real input dispatch facade behind `InputFacade`.
  - Deliverable: add a Windows-only facade module, likely `src/nadikt/infrastructure/platform/windows/input_facade.py`, that checks unsafe modifiers and dispatches clipboard paste with a confirmed low-level send result.
  - Expected behavior: safe modifier state allows paste dispatch; pressed Ctrl/Alt/Win/Shift or stuck modifiers return `modifier_unsafe`; direct Unicode fallback stays disabled unless explicitly requested by CLI/options.
  - Files: `src/nadikt/infrastructure/platform/windows/input.py`, new `src/nadikt/infrastructure/platform/windows/input_facade.py`, fake-backed tests for modifier preflight and dispatch failure.
  - Dependency notes: Windows API imports must be lazy/platform-guarded; direct Unicode fallback must stay opt-in and disabled in the first acceptance run unless paste dispatch cannot be tested otherwise.
  - Logging requirements: DEBUG for modifier preflight, dispatch method and outcome only; never log text content, target identity, key timing details that expose user activity or raw handles.

- [x] Task 4: Lock and preflight the acceptance ASR package contract before real Windows composition.
  - Deliverable: align the private acceptance package requirements in docs with `validate_model_package_binding()` and add/adjust tests for any runtime validation gaps that would block the selected controlled package.
  - Expected behavior: selected faster-whisper package can be validated from private `inventory.json` without SDK import; if GigaAM is used, required local tools such as controlled `ffmpeg` are validated/discovered without relying on ambient `PATH`.
  - Files: `src/nadikt/infrastructure/model_packages/validation.py`, `tests/integration/test_runtime_model_package_validation.py`, `model_packs/README.md`, `docs/getting-started.md`.
  - Dependency notes: this task must complete before real CLI composition/runbook work, because package validation failure blocks the entire acceptance run before target/audio/insertion can be tested.
  - Logging requirements: DEBUG for validation phase/outcome, package_id, candidate_id, backend and checksum prefixes only; never log private inventory path, package root, model file path, SDK stderr, URLs or raw exception text.

### Phase 2: Controlled Composition And Capture Hardening
- [ ] Task 5: Wire real Windows facades into the controlled slice composition behind explicit opt-in.
  - Deliverable: update `build_windows_dictation_slice()` or add a narrow composition helper that injects real UIA/clipboard/input facades only on Windows and only when an explicit CLI flag/env is set, for example `--enable-real-windows-facades` or `NADIKT_ENABLE_REAL_WINDOWS_FACADES=1`.
  - Expected behavior: default fail-closed behavior remains available for tests/non-Windows; real Windows run no longer fails solely because facades are missing.
  - Files: `src/nadikt/bootstrap.py`, `src/nadikt/infrastructure/platform/windows/__init__.py`, `src/nadikt/presentation/cli/windows_dictation_slice.py`, unit tests with fake composition.
  - Dependency notes: depends on Tasks 1-4; non-Windows and no-opt-in code paths must continue to fail closed rather than importing or invoking Windows APIs.
  - Logging requirements: INFO for controlled Windows capabilities enabled/disabled by category; DEBUG for composition outcome; never log local model paths, private inventory paths or target identity.

- [ ] Task 6: Harden bounded microphone capture outcomes for Windows acceptance.
  - Deliverable: refine `WindowsAudioCaptureAdapter` error mapping for unavailable default mic, invalid selected device, permission/capture failure and disconnect-like failures; preserve temp cleanup behavior.
  - Expected behavior: acceptance rows `WDS-021` and `WDS-025` can record typed safe outcomes instead of generic crashes; capture remains bounded and cleans temp audio best-effort.
  - Files: `src/nadikt/infrastructure/audio/windows_capture.py`, `src/nadikt/domain/ports/audio.py` only if an existing outcome is insufficient, fake-backed tests.
  - Dependency notes: preserve the cleanup lifecycle fix: cleanup failures must not override already computed primary outcomes.
  - Logging requirements: DEBUG for capture start/complete/failure with duration bucket, sample rate, channel count and failure_code; never log audio path, device name or raw driver error text if it may include private device labels.

- [ ] Task 7: Prevent empty-output insertion in the one-shot pipeline and expose safe audio-level evidence.
  - Deliverable: ensure empty normalized ASR text is retained as a safe non-insert outcome instead of preparing clipboard/inserting empty text; carry `AudioLevelStatus` into safe diagnostics for short/silence acceptance rows.
  - Expected behavior: `WDS-022` and `WDS-023` pass with no empty insertion when normalized text is empty. If ASR hallucinates non-empty text from silence, record it as an ASR/audio acceptance blocker rather than pretending full VAD/no-speech detection exists in this slice.
  - Files: `src/nadikt/application/services/dictation_pipeline.py`, possibly `src/nadikt/domain/dictation/session.py`, `tests/unit/test_dictation_pipeline.py`.
  - Dependency notes: do not add long VAD or streaming segmentation in this branch; keep the guard minimal and deterministic.
  - Logging requirements: DEBUG for empty/silence-safe outcome with text_chars only; never log transcript text or audio payload.

### Phase 3: Tests And Opt-In Windows Checks
- [ ] Task 8: Add fake-backed contract tests for real facade adapters and fail-closed policy.
  - Deliverable: tests that exercise safe target, password/protected target, target changed, clipboard unsafe, clipboard sequence race, modifier unsafe and dispatch failure using injected fake low-level facades where possible.
  - Expected behavior: safety outcomes are deterministic and do not require real Windows host for core policy checks.
  - Files: `tests/unit/`, `tests/contract/test_insertion_port_contract.py`, `tests/unit/test_insertion_service.py`, `tests/unit/test_windows_dictation_slice_cli.py`.
  - Dependency notes: depends on Tasks 1-7; include coverage for no-opt-in/default fail-closed composition.
  - Logging requirements: tests may assert outcome codes and redacted context only; never introduce sample transcript, clipboard payload or real window identifiers into assertions.

- [ ] Task 9: Extend opt-in Windows smoke tests for controlled real-run prerequisites.
  - Deliverable: expand `tests/windows/test_windows_dictation_slice_opt_in.py` or add a separate opt-in test module that validates required environment variables, Windows platform, optional dependency imports, local package validation and dry capability probes without running a full dictation unless explicitly enabled.
  - Expected behavior: `NADIKT_WINDOWS_SLICE_TESTS=1` reports missing prerequisites clearly; destructive/manual scenarios require a second explicit opt-in flag.
  - Files: `tests/windows/test_windows_dictation_slice_opt_in.py`, possibly new `tests/windows/test_windows_dictation_slice_real_smoke.py`.
  - Dependency notes: depends on Tasks 4 and 5 so smoke checks validate the real package preflight and explicit facade opt-in mechanism.
  - Logging requirements: INFO/DEBUG output may include safe config presence and backend/package IDs, never actual paths or private asset names.

- [ ] Task 10: Add CLI diagnostics needed for manual acceptance without leaking private data.
  - Deliverable: CLI prints machine-readable JSON statuses for capability readiness, target capture, capture/ASR/insert outcome and pending clipboard settlement.
  - Expected behavior: operator can copy allowed evidence fields into the acceptance matrix without exposing transcript/audio/clipboard/private paths.
  - Files: `src/nadikt/presentation/cli/windows_dictation_slice.py`, `docs/getting-started.md`, tests for JSON status shape.
  - Dependency notes: depends on Tasks 4-7; diagnostics should report package/capability readiness before destructive target mutation.
  - Logging requirements: INFO/DEBUG with safe outcome codes, duration buckets, backend/candidate/package IDs and blocker status only; never log transcripts, local paths or target names.

### Phase 4: Manual Acceptance Procedure And Evidence
- [ ] Task 11: Document exact Windows host runbook for the controlled CLI acceptance pass.
  - Deliverable: update docs with environment setup, private model package prerequisites, command shape, Notepad baseline procedure, failure triage and clipboard settlement instructions.
  - Expected behavior: a developer can run the same controlled scenario on Windows without guessing dependency/env names and without committing private evidence.
  - Files: `docs/getting-started.md`, `docs/testing.md`, `docs/research/windows_dictation_slice_acceptance.md`.
  - Dependency notes: depends on Tasks 4, 5, 9 and 10 so the documented command matches the real opt-in flags and package preflight.
  - Logging requirements: documentation must instruct `NADIKT_LOG_LEVEL=DEBUG` for diagnosis and explicitly forbid sensitive payloads in logs/evidence.

- [ ] Task 12: Execute and record the first Windows acceptance matrix update.
  - Deliverable: run the controlled harness on Windows host and update `docs/research/windows_dictation_slice_acceptance.md` rows with `PASS`, `FAIL` or explicit blocker for the baseline scenarios listed in Acceptance Gate.
  - Expected behavior: at least `WDS-001` has a real result; if blocked, the blocker must identify the failing boundary (`target`, `clipboard`, `input`, `audio`, `asr_package`, `asr_load`) using safe evidence only.
  - Files: `docs/research/windows_dictation_slice_acceptance.md`.
  - Dependency notes: depends on all implementation/test/runbook tasks. If real Windows host or private package is unavailable in the current environment, record `FAIL`/blocker rather than marking rows accepted.
  - Logging requirements: record only allowed evidence fields from the matrix; no transcript text, audio paths, clipboard contents, window titles, process names, filenames, handles, PIDs, local model paths, usernames or private asset locations.

## Implementation Notes
- Keep `domain` and `application` free of Windows API, PySide6 and concrete ASR SDK imports.
- Use Python standard library or already optional Windows dependencies first; add new runtime dependencies only if a real Windows facade cannot be implemented safely without them.
- Real facades must remain adapter-owned details. Raw OS handles, COM objects, clipboard payloads and device labels must not cross into application/domain DTOs.
- If GigaAM local package loading remains blocked, use the validated faster-whisper local package for the first Windows acceptance pass; do not declare final ASR choice from this result alone.
