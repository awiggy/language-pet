"""Small native global-hotkey adapter for Language Pet.

The macOS implementation uses Carbon's RegisterEventHotKey API. Unlike a
global key-event monitor, this does not require Accessibility/Input Monitoring
permission and does not consume the keystroke from the foreground app.
"""

from __future__ import annotations

import ctypes
import logging
import sys

from PySide6.QtCore import QObject, Signal


MAC_SCREENSHOT_HOTKEY_LABEL = "⌃⌥O"
MAC_SCREENSHOT_KEY_CODE = 31  # kVK_ANSI_O
MAC_CONTROL_KEY = 1 << 12
MAC_OPTION_KEY = 1 << 11


class _EventHotKeyID(ctypes.Structure):
    _fields_ = [("signature", ctypes.c_uint32), ("identifier", ctypes.c_uint32)]


class _EventTypeSpec(ctypes.Structure):
    _fields_ = [("event_class", ctypes.c_uint32), ("event_kind", ctypes.c_uint32)]


def _four_char_code(value: bytes) -> int:
    return int.from_bytes(value, "big")


class GlobalScreenshotHotkey(QObject):
    """Register Control+Option+O globally on macOS.

    Other platforms currently report unavailable instead of pretending that a
    Qt application shortcut is global. A Windows native backend can implement
    the same public object later.
    """

    triggered = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.available = False
        self.label = MAC_SCREENSHOT_HOTKEY_LABEL if sys.platform == "darwin" else ""
        self._carbon = None
        self._handler_callback = None
        self._handler_ref = ctypes.c_void_p()
        self._hotkey_ref = ctypes.c_void_p()
        if sys.platform == "darwin":
            self._register_macos()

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

            def handle_hotkey(_next_handler, _event, _user_data) -> int:
                self.triggered.emit()
                return 0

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

            hotkey_id = _EventHotKeyID(_four_char_code(b"LPET"), 1)
            register_status = carbon.RegisterEventHotKey(
                MAC_SCREENSHOT_KEY_CODE,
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
            logging.info("global_screenshot_hotkey_registered shortcut=%s", self.label)
        except Exception:
            logging.exception("global_screenshot_hotkey_registration_failed")
            self.available = False

    def close(self) -> None:
        if self._carbon is not None and self._hotkey_ref:
            self._carbon.UnregisterEventHotKey(self._hotkey_ref)
        if self._carbon is not None and self._handler_ref:
            self._carbon.RemoveEventHandler(self._handler_ref)
        self._hotkey_ref = ctypes.c_void_p()
        self._handler_ref = ctypes.c_void_p()
        self.available = False
        self._carbon = None

