"""Draw a remembered password inside the desktop client's password field."""
from __future__ import annotations

import ctypes as ct
from ctypes import wintypes as wt
from concurrent.futures import Future, TimeoutError
import os
import threading

CLASS_NAME = "UnitflowSchoolPassword"
WNDPROC = getattr(ct, "WINFUNCTYPE", ct.CFUNCTYPE)(ct.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class _WindowClass(ct.Structure):
    _fields_ = [("style", wt.UINT), ("procedure", WNDPROC), ("classExtra", ct.c_int),
                ("windowExtra", ct.c_int), ("instance", wt.HINSTANCE), ("icon", wt.HANDLE),
                ("cursor", wt.HANDLE), ("background", wt.HBRUSH), ("menu", wt.LPCWSTR),
                ("name", wt.LPCWSTR)]


class _Paint(ct.Structure):
    _fields_ = [("dc", wt.HDC), ("erase", wt.BOOL), ("rect", wt.RECT), ("restore", wt.BOOL),
                ("update", wt.BOOL), ("reserved", ct.c_ubyte * 32)]


class PasswordDisplay:
    """The service lock serializes show/hide. The native thread owns the HWND."""

    def __init__(self, parent=None):
        self.parent = int(parent) if str(parent).isdecimal() else 0
        self.parent_pid = os.getppid()
        self.thread = None
        self.stop = threading.Event()

    def hide(self):
        self.stop.set()
        if self.thread is not None:
            self.thread.join(timeout=2)
            if not self.thread.is_alive():
                self.thread = None

    def show(self, password, bounds):
        if self.thread is not None or not 0 < self.parent < 1 << (8 * ct.sizeof(wt.HWND)):
            return False
        self.stop = threading.Event()
        ready = Future()
        self.thread = threading.Thread(target=self._run, args=(password, bounds, ready),
                                       daemon=True, name="unitflow-password-field")
        self.thread.start()
        try:
            return ready.result(timeout=2)
        except TimeoutError:
            self.stop.set()
            return False

    def _run(self, password, bounds, ready):
        try:
            field = _PasswordField(self.parent, self.parent_pid, self.stop)
            field.run(password, bounds, ready)
        except (OSError, AttributeError):
            pass
        finally:
            if not ready.done():
                ready.set_result(False)


class _PasswordField:
    def __init__(self, parent, parent_pid, stop):
        self.parent, self.parent_pid, self.stop = parent, parent_pid, stop
        self.text = None
        self.font = None
        self.mouse_x = 0
        self.painted = False
        user = ct.WinDLL("user32", use_last_error=True, winmode=0x800)
        gdi = ct.WinDLL("gdi32", use_last_error=True, winmode=0x800)
        kernel = ct.WinDLL("kernel32", use_last_error=True, winmode=0x800)

        def bind(lib, name, result, *args):
            function = getattr(lib, name)
            function.restype, function.argtypes = result, args
            return function

        self.module = bind(kernel, "GetModuleHandleW", wt.HINSTANCE, wt.LPCWSTR)(None)
        self.register = bind(user, "RegisterClassW", wt.ATOM, ct.POINTER(_WindowClass))
        self.unregister = bind(user, "UnregisterClassW", wt.BOOL, wt.LPCWSTR, wt.HINSTANCE)
        self.create = bind(user, "CreateWindowExW", wt.HWND, wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
                           ct.c_int, ct.c_int, ct.c_int, ct.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID)
        self.destroy = bind(user, "DestroyWindow", wt.BOOL, wt.HWND)
        self.set_opacity = bind(user, "SetLayeredWindowAttributes", wt.BOOL, wt.HWND, wt.DWORD, wt.BYTE, wt.DWORD)
        self.set_dpi = bind(user, "SetThreadDpiAwarenessContext", wt.HANDLE, wt.HANDLE)
        self.window_pid = bind(user, "GetWindowThreadProcessId", wt.DWORD, wt.HWND, ct.POINTER(wt.DWORD))
        self.foreground = bind(user, "GetForegroundWindow", wt.HWND)
        self.visible = bind(user, "IsWindowVisible", wt.BOOL, wt.HWND)
        self.minimized = bind(user, "IsIconic", wt.BOOL, wt.HWND)
        self.client = bind(user, "GetClientRect", wt.BOOL, wt.HWND, ct.POINTER(wt.RECT))
        self.position = bind(user, "SetWindowPos", wt.BOOL, wt.HWND, wt.HWND, ct.c_int, ct.c_int,
                             ct.c_int, ct.c_int, wt.UINT)
        self.update = bind(user, "UpdateWindow", wt.BOOL, wt.HWND)
        self.peek = bind(user, "PeekMessageW", wt.BOOL, ct.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT)
        self.dispatch = bind(user, "DispatchMessageW", ct.c_ssize_t, ct.POINTER(wt.MSG))
        self.default = bind(user, "DefWindowProcW", ct.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
        self.invalidate = bind(user, "InvalidateRect", wt.BOOL, wt.HWND, ct.POINTER(wt.RECT), wt.BOOL)
        self.begin_paint = bind(user, "BeginPaint", wt.HDC, wt.HWND, ct.POINTER(_Paint))
        self.end_paint = bind(user, "EndPaint", wt.BOOL, wt.HWND, ct.POINTER(_Paint))
        self.fill = bind(user, "FillRect", ct.c_int, wt.HDC, ct.POINTER(wt.RECT), wt.HBRUSH)
        self.draw_text = bind(user, "DrawTextW", ct.c_int, wt.HDC, wt.LPCWSTR, ct.c_int, ct.POINTER(wt.RECT), wt.UINT)
        self.white = bind(gdi, "GetStockObject", wt.HANDLE, ct.c_int)(0)  # WHITE_BRUSH
        self.create_font = bind(gdi, "CreateFontW", wt.HFONT, *([ct.c_int] * 5), *([wt.DWORD] * 8), wt.LPCWSTR)
        self.select = bind(gdi, "SelectObject", wt.HANDLE, wt.HDC, wt.HANDLE)
        self.delete = bind(gdi, "DeleteObject", wt.BOOL, wt.HANDLE)
        self.set_color = bind(gdi, "SetTextColor", wt.DWORD, wt.HDC, wt.DWORD)
        self.cursor = bind(user, "LoadCursorW", wt.HANDLE, wt.HINSTANCE, ct.c_void_p)(None, 32512)  # IDC_ARROW

    def _active(self):
        pid = wt.DWORD()
        self.window_pid(self.parent, ct.byref(pid))
        return (pid.value == self.parent_pid and self.foreground() == self.parent
                and self.visible(self.parent) and not self.minimized(self.parent))

    def run(self, password, bounds, ready):
        if not self.set_dpi(-4) or not self._active():  # PER_MONITOR_AWARE_V2 on this dedicated thread
            return
        client = wt.RECT()
        if not self.client(self.parent, ct.byref(client)):
            return
        x, y, width, height = bounds
        width, height = min(width, client.right - x), min(height, client.bottom - y)
        if width <= 0 or height <= 0:
            return
        self.text = ct.create_unicode_buffer(password)
        callback = WNDPROC(self._message)
        window_class = _WindowClass(procedure=callback, instance=self.module, cursor=self.cursor, name=CLASS_NAME)
        if not self.register(ct.byref(window_class)):
            return
        hwnd = None
        try:
            # The field's 20 CSS-pixel slot includes both renderer zoom and monitor scaling.
            self.font = self.create_font(-max(1, round(bounds[3] * 13 / 20)), 0, 0, 0, 400, 0, 0, 0,
                                         1, 0, 0, 5, 0, "Segoe UI")
            # Use a layered child so DWM composites the field over Chromium's DirectComposition surface.
            # WS_EX_LAYERED | WS_EX_NOPARENTNOTIFY, WS_CHILD | WS_CLIPSIBLINGS.
            hwnd = self.create(0x80004, CLASS_NAME, "", 0x44000000, x, y, width, height, self.parent, None, self.module, None)
            if not hwnd or not self.set_opacity(hwnd, 0, 255, 2) or not self.font:
                return
            if self.stop.is_set() or not self._active():
                return
            # Raise above the Chromium content without taking keyboard focus.
            if not self.position(hwnd, 0, x, y, width, height, 0x0050):  # SWP_SHOWWINDOW | SWP_NOACTIVATE
                return
            self.update(hwnd)
            if not self.painted:
                return
            ready.set_result(True)
            message = wt.MSG()
            while not self.stop.is_set() and self._active():
                while not self.stop.is_set() and self.peek(ct.byref(message), None, 0, 0, 1):
                    self.dispatch(ct.byref(message))
                self.stop.wait(.025)
        finally:
            if hwnd:
                self.destroy(hwnd)
            if self.font:
                self.delete(self.font)
            self.unregister(CLASS_NAME, self.module)
            ct.memset(ct.addressof(self.text), 0, ct.sizeof(self.text))

    def _message(self, hwnd, message, wparam, lparam):
        if message == 0x000F:  # WM_PAINT
            paint = _Paint()
            dc = self.begin_paint(hwnd, ct.byref(paint))
            try:
                rect = wt.RECT()
                if dc and self.client(hwnd, ct.byref(rect)) and self._active() and not self.stop.is_set():
                    self.painted = self._draw(dc, rect)
            finally:
                self.end_paint(hwnd, ct.byref(paint))
            return 0
        if message == 0x0200:  # WM_MOUSEMOVE pans text wider than the field.
            self.mouse_x = ct.c_short(lparam & 0xffff).value
            self.invalidate(hwnd, None, False)
            return 0
        if message == 0x0082:  # WM_NCDESTROY also arrives when the Electron parent closes.
            self.stop.set()
        return self.default(hwnd, message, wparam, lparam)

    def _draw(self, dc, rect):
        self.fill(dc, ct.byref(rect), self.white)
        previous = self.select(dc, self.font)
        try:
            self.set_color(dc, 0x2B2520)
            flags = 0x0800 | 0x0020  # DT_NOPREFIX (literal '&') | DT_SINGLELINE
            measured = wt.RECT()
            self.draw_text(dc, self.text, -1, ct.byref(measured), flags | 0x0400)  # DT_CALCRECT
            overflow = max(0, measured.right - rect.right)
            travel = max(1, rect.right - 1)
            rect.left = -(overflow * min(travel, max(0, self.mouse_x)) // travel)
            return bool(self.draw_text(dc, self.text, -1, ct.byref(rect), flags | 0x0004))  # DT_VCENTER
        finally:
            self.select(dc, previous)
