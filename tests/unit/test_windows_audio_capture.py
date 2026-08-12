from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SRC = Path(__file__).resolve().parents[2] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from nadikt.domain.ports.audio import AudioCaptureError, AudioCaptureFailureCode, AudioCaptureOptions
from nadikt.infrastructure.audio.windows_capture import WindowsAudioCaptureAdapter


class WindowsAudioCaptureAdapterTest(unittest.TestCase):
    def test_missing_default_input_is_device_unavailable(self) -> None:
        adapter = WindowsAudioCaptureAdapter()
        sounddevice = FakeSoundDevice(default_input=-1, devices=[])

        with self.assertRaises(AudioCaptureError) as context:
            with patch.object(adapter, "_ensure_windows", return_value=None):
                with patch.object(adapter, "_load_sounddevice", return_value=sounddevice):
                    adapter.capture_once(_options())

        self.assertEqual(AudioCaptureFailureCode.DEVICE_UNAVAILABLE, context.exception.failure.code)

    def test_invalid_selected_device_is_typed_failure(self) -> None:
        adapter = WindowsAudioCaptureAdapter()
        sounddevice = FakeSoundDevice(default_input=0, devices=[{"max_input_channels": 1, "hostapi": 0}])

        with self.assertRaises(AudioCaptureError) as context:
            with patch.object(adapter, "_ensure_windows", return_value=None):
                with patch.object(adapter, "_load_sounddevice", return_value=sounddevice):
                    adapter.capture_once(_options(selected_device_id="missing"))

        self.assertEqual(AudioCaptureFailureCode.INVALID_DEVICE, context.exception.failure.code)

    def test_permission_failure_is_typed_without_raw_driver_text(self) -> None:
        adapter = WindowsAudioCaptureAdapter()
        sounddevice = FakeSoundDevice(default_input=0, devices=[{"max_input_channels": 1, "hostapi": 0}], rec_error=PermissionError("private mic name"))

        with self.assertRaises(AudioCaptureError) as context:
            with patch.object(adapter, "_ensure_windows", return_value=None):
                with patch.object(adapter, "_load_sounddevice", return_value=sounddevice):
                    adapter.capture_once(_options())

        self.assertEqual(AudioCaptureFailureCode.PERMISSION_DENIED, context.exception.failure.code)
        self.assertNotIn("private mic name", repr(context.exception.failure))

    def test_disconnect_like_failure_is_typed(self) -> None:
        adapter = WindowsAudioCaptureAdapter()
        sounddevice = FakeSoundDevice(default_input=0, devices=[{"max_input_channels": 1, "hostapi": 0}], wait_error=DeviceDisconnectedError("private device label"))

        with self.assertRaises(AudioCaptureError) as context:
            with patch.object(adapter, "_ensure_windows", return_value=None):
                with patch.object(adapter, "_load_sounddevice", return_value=sounddevice):
                    adapter.capture_once(_options())

        self.assertEqual(AudioCaptureFailureCode.DEVICE_DISCONNECTED, context.exception.failure.code)


class FakeSoundDevice:
    def __init__(self, *, default_input: int, devices: list[dict[str, object]], rec_error: Exception | None = None, wait_error: Exception | None = None) -> None:
        self.default = FakeDefault(default_input)
        self._devices = devices
        self._rec_error = rec_error
        self._wait_error = wait_error

    def query_devices(self) -> list[dict[str, object]]:
        return self._devices

    def rec(self, frames: int, *, samplerate: int, channels: int, dtype: str, device: int | None) -> object:
        if self._rec_error is not None:
            raise self._rec_error
        return FakeRecording()

    def wait(self) -> None:
        if self._wait_error is not None:
            raise self._wait_error


class FakeDefault:
    def __init__(self, input_device: int) -> None:
        self.device = (input_device, None)


class FakeRecording:
    def flatten(self) -> list[int]:
        return [0]

    def tobytes(self) -> bytes:
        return b"\x00\x00"


class DeviceDisconnectedError(Exception):
    pass


def _options(selected_device_id: str | None = None) -> AudioCaptureOptions:
    return AudioCaptureOptions(1.0, 16000, selected_device_id=selected_device_id)


if __name__ == "__main__":
    unittest.main()
