"""Small native global-hotkey adapter for Language Pet.

The macOS implementation uses Carbon's RegisterEventHotKey API. Unlike a
global key-event monitor, this does not require Accessibility/Input Monitoring
permission and does not consume the keystroke from the foreground app.
"""

from __future__ import annotations

import ctypes
import logging
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, Signal


MAC_SCREENSHOT_HOTKEY_LABEL = "⌃⌥O"
MAC_SCREENSHOT_KEY_CODE = 31  # kVK_ANSI_O
MAC_HISTORY_HOTKEY_LABEL = "⌃⌥K"
MAC_HISTORY_KEY_CODE = 40  # kVK_ANSI_K
WINDOWS_SCREENSHOT_HOTKEY_LABEL = "Ctrl+Alt+O"
WINDOWS_HISTORY_HOTKEY_LABEL = "Ctrl+Alt+K"
WINDOWS_SCREENSHOT_VIRTUAL_KEY = 0x4F
WINDOWS_HISTORY_VIRTUAL_KEY = 0x4B
MAC_CONTROL_KEY = 1 << 12
MAC_OPTION_KEY = 1 << 11


class _EventHotKeyID(ctypes.Structure):
    _fields_ = [("signature", ctypes.c_uint32), ("identifier", ctypes.c_uint32)]


class _EventTypeSpec(ctypes.Structure):
    _fields_ = [("event_class", ctypes.c_uint32), ("event_kind", ctypes.c_uint32)]


def _four_char_code(value: bytes) -> int:
    return int.from_bytes(value, "big")


class _WindowsHotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, owner: "_GlobalMacHotkey") -> None:
        super().__init__()
        self.owner = owner

    def nativeEventFilter(self, _event_type, message):  # pragma: no cover - Windows only
        import ctypes.wintypes

        msg = ctypes.wintypes.MSG.from_address(int(message))
        if msg.message == 0x0312 and int(msg.wParam) == self.owner._windows_hotkey_id:
            self.owner.triggered.emit()
            return True, 0
        return False, 0


class _GlobalMacHotkey(QObject):
    """Register one native global shortcut on macOS or Windows.

    Other platforms currently report unavailable instead of pretending that a
    Qt application shortcut is global. A Windows native backend can implement
    the same public object later.
    """

    triggered = Signal()

    def __init__(
        self,
        label: str,
        key_code: int,
        signature: bytes,
        identifier: int,
        log_name: str,
        windows_label: str,
        windows_virtual_key: int,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.available = False
        self.label = (
            label
            if sys.platform == "darwin"
            else windows_label if sys.platform == "win32" else ""
        )
        self._key_code = key_code
        self._signature = _four_char_code(signature)
        self._identifier = identifier
        self._log_name = log_name
        self._windows_virtual_key = windows_virtual_key
        self._windows_hotkey_id = 0x4C50 + identifier
        self._windows_filter = None
        self._carbon = None
        self._handler_callback = None
        self._handler_ref = ctypes.c_void_p()
        self._hotkey_ref = ctypes.c_void_p()
        if sys.platform == "darwin":
            self._register_macos()
        elif sys.platform == "win32":
            self._register_windows()

    def _register_windows(self) -> None:  # pragma: no cover - Windows only
        try:
            user32 = ctypes.windll.user32
            if not user32.RegisterHotKey(
                None,
                self._windows_hotkey_id,
                0x0001 | 0x0002,  # MOD_ALT | MOD_CONTROL
                self._windows_virtual_key,
            ):
                raise RuntimeError("RegisterHotKey returned false")
            app = QCoreApplication.instance()
            if app is None:
                user32.UnregisterHotKey(None, self._windows_hotkey_id)
                raise RuntimeError("QCoreApplication is not running")
            self._windows_filter = _WindowsHotkeyFilter(self)
            app.installNativeEventFilter(self._windows_filter)
            self.available = True
            logging.info(
                "global_hotkey_registered name=%s shortcut=%s",
                self._log_name,
                self.label,
            )
        except Exception:
            logging.exception(
                "global_hotkey_registration_failed name=%s",
                self._log_name,
            )
            self.available = False

    def _register_macos(self) -> None:
        try:
            carbon = ctypes.cdll.LoadLibrary(
                "/System/Library/Frameworks/Carbon.framework/Carbon"
            )
            handler_type = ctypes.CFUNCTYPE(
                ctypes.c_int32,
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.c_void_p,
            )
            carbon.GetApplicationEventTarget.restype = ctypes.c_void_p
            carbon.InstallEventHandler.argtypes = [
                ctypes.c_void_p,
                handler_type,
                ctypes.c_uint32,
                ctypes.POINTER(_EventTypeSpec),
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_void_p),
            ]
            carbon.InstallEventHandler.restype = ctypes.c_int32
            carbon.RegisterEventHotKey.argtypes = [
                ctypes.c_uint32,
                ctypes.c_uint32,
                _EventHotKeyID,
                ctypes.c_void_p,
                ctypes.c_uint32,
                ctypes.POINTER(ctypes.c_void_p),
            ]
            carbon.RegisterEventHotKey.restype = ctypes.c_int32
            carbon.UnregisterEventHotKey.argtypes = [ctypes.c_void_p]
            carbon.UnregisterEventHotKey.restype = ctypes.c_int32
            carbon.RemoveEventHandler.argtypes = [ctypes.c_void_p]
            carbon.RemoveEventHandler.restype = ctypes.c_int32
            carbon.GetEventParameter.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint32,
                ctypes.c_uint32,
                ctypes.c_void_p,
                ctypes.c_size_t,
                ctypes.c_void_p,
                ctypes.c_void_p,
            ]
            carbon.GetEventParameter.restype = ctypes.c_int32

            def handle_hotkey(_next_handler, _event, _user_data) -> int:
                hotkey_id = _EventHotKeyID()
                status = carbon.GetEventParameter(
                    _event,
                    _four_char_code(b"----"),  # kEventParamDirectObject
                    _four_char_code(b"hkid"),  # typeEventHotKeyID
                    None,
                    ctypes.sizeof(hotkey_id),
                    None,
                    ctypes.byref(hotkey_id),
                )
                if (
                    status == 0
                    and hotkey_id.signature == self._signature
                    and hotkey_id.identifier == self._identifier
                ):
                    self.triggered.emit()
                    return 0
                return -9874  # eventNotHandledErr

            self._handler_callback = handler_type(handle_hotkey)
            event_type = _EventTypeSpec(
                _four_char_code(b"keyb"),
                6,  # kEventHotKeyPressed
            )
            target = carbon.GetApplicationEventTarget()
            install_status = carbon.InstallEventHandler(
                target,
                self._handler_callback,
                1,
                ctypes.byref(event_type),
                None,
                ctypes.byref(self._handler_ref),
            )
            if install_status != 0:
                raise RuntimeError(f"InstallEventHandler returned {install_status}")

            hotkey_id = _EventHotKeyID(self._signature, self._identifier)
            register_status = carbon.RegisterEventHotKey(
                self._key_code,
                MAC_CONTROL_KEY | MAC_OPTION_KEY,
                hotkey_id,
                target,
                0,
                ctypes.byref(self._hotkey_ref),
            )
            if register_status != 0:
                carbon.RemoveEventHandler(self._handler_ref)
                self._handler_ref = ctypes.c_void_p()
                raise RuntimeError(f"RegisterEventHotKey returned {register_status}")

            self._carbon = carbon
            self.available = True
            logging.info(
                "global_hotkey_registered name=%s shortcut=%s",
                self._log_name,
                self.label,
            )
        except Exception:
            logging.exception(
                "global_hotkey_registration_failed name=%s",
                self._log_name,
            )
            self.available = False

    def close(self) -> None:
        if sys.platform == "win32" and self.available:  # pragma: no cover - Windows only
            app = QCoreApplication.instance()
            if app is not None and self._windows_filter is not None:
                app.removeNativeEventFilter(self._windows_filter)
            ctypes.windll.user32.UnregisterHotKey(None, self._windows_hotkey_id)
            self._windows_filter = None
        if self._carbon is not None and self._hotkey_ref:
            self._carbon.UnregisterEventHotKey(self._hotkey_ref)
        if self._carbon is not None and self._handler_ref:
            self._carbon.RemoveEventHandler(self._handler_ref)
        self._hotkey_ref = ctypes.c_void_p()
        self._handler_ref = ctypes.c_void_p()
        self.available = False
        self._carbon = None


class GlobalScreenshotHotkey(_GlobalMacHotkey):
    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(
            MAC_SCREENSHOT_HOTKEY_LABEL,
            MAC_SCREENSHOT_KEY_CODE,
            b"LPET",
            1,
            "screenshot",
            WINDOWS_SCREENSHOT_HOTKEY_LABEL,
            WINDOWS_SCREENSHOT_VIRTUAL_KEY,
            parent,
        )


class GlobalClipboardHistoryHotkey(_GlobalMacHotkey):
    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(
            MAC_HISTORY_HOTKEY_LABEL,
            MAC_HISTORY_KEY_CODE,
            b"LPHI",
            2,
            "clipboard_history",
            WINDOWS_HISTORY_HOTKEY_LABEL,
            WINDOWS_HISTORY_VIRTUAL_KEY,
            parent,
        )
