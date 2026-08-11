"""Windows platform adapter boundaries."""

from nadikt.infrastructure.platform.windows.uia import UiaElementProbe, UiaTargetSafetyProvider
from nadikt.infrastructure.platform.windows.clipboard import ClipboardSafeSnapshot, WindowsClipboardTransactionAdapter
from nadikt.infrastructure.platform.windows.clipboard_facade import WindowsClipboardFacade
from nadikt.infrastructure.platform.windows.input import WindowsInputDispatchAdapter
from nadikt.infrastructure.platform.windows.input_facade import WindowsInputFacade
from nadikt.infrastructure.platform.windows.target import WindowsTargetAdapter
from nadikt.infrastructure.platform.windows.uia_facade import WindowsUiaFacade

__all__ = [
    "ClipboardSafeSnapshot",
    "UiaElementProbe",
    "UiaTargetSafetyProvider",
    "WindowsClipboardTransactionAdapter",
    "WindowsClipboardFacade",
    "WindowsInputDispatchAdapter",
    "WindowsInputFacade",
    "WindowsTargetAdapter",
    "WindowsUiaFacade",
]
