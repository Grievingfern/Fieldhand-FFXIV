"""Foreground-only Windows adapter. No process access, network, or external packages."""
from __future__ import annotations

import ctypes as C
import sys
import time
from dataclasses import dataclass

from engine import DIRECTIONS, HEIGHT, WIDTH, MIN_MATCH, Halt, Patch, Sample, View, correlation

# Fixed sizes are also useful when testing the ABI from a different OS.
DWORD, WORD, LONG = C.c_uint32, C.c_uint16, C.c_int32
HANDLE, BOOL, UINT = C.c_void_p, C.c_int, C.c_uint
PTR = C.c_size_t
WIN = sys.platform == "win32"


class Point(C.Structure):
    _fields_ = [("x", LONG), ("y", LONG)]


class Rect(C.Structure):
    _fields_ = [("left", LONG), ("top", LONG), ("right", LONG), ("bottom", LONG)]


class BitmapInfo(C.Structure):
    _fields_ = [("size", DWORD), ("width", LONG), ("height", LONG), ("planes", WORD),
                ("bits", WORD), ("compression", DWORD), ("image_size", DWORD),
                ("xppm", LONG), ("yppm", LONG), ("used", DWORD), ("important", DWORD),
                ("unused_color", DWORD)]


class KeyInput(C.Structure):
    _fields_ = [("vk", WORD), ("scan", WORD), ("flags", DWORD), ("time", DWORD), ("extra", PTR)]


class MouseInput(C.Structure):
    _fields_ = [("dx", LONG), ("dy", LONG), ("data", DWORD), ("flags", DWORD),
                ("time", DWORD), ("extra", PTR)]


class Payload(C.Union):
    _fields_ = [("keyboard", KeyInput), ("mouse", MouseInput)]


class Input(C.Structure):
    _fields_ = [("kind", DWORD), ("data", Payload)]


if WIN:
    user = C.WinDLL("user32", use_last_error=True)
    gdi = C.WinDLL("gdi32", use_last_error=True)

    def signature(lib, name, result, *args):
        f = getattr(lib, name)
        f.restype = result
        f.argtypes = args
        return f

    foreground = signature(user, "GetForegroundWindow", HANDLE)
    get_title = signature(user, "GetWindowTextW", C.c_int, HANDLE, C.c_wchar_p, C.c_int)
    get_class = signature(user, "GetClassNameW", C.c_int, HANDLE, C.c_wchar_p, C.c_int)
    get_client = signature(user, "GetClientRect", BOOL, HANDLE, C.POINTER(Rect))
    to_screen = signature(user, "ClientToScreen", BOOL, HANDLE, C.POINTER(Point))
    get_cursor = signature(user, "GetCursorPos", BOOL, C.POINTER(Point))
    set_cursor = signature(user, "SetCursorPos", BOOL, C.c_int, C.c_int)
    at_point = signature(user, "WindowFromPoint", HANDLE, Point)
    root_of = signature(user, "GetAncestor", HANDLE, HANDLE, UINT)
    key_state = signature(user, "GetAsyncKeyState", C.c_int16, C.c_int)
    send_input = signature(user, "SendInput", UINT, UINT, C.POINTER(Input), C.c_int)
    get_dc = signature(user, "GetDC", HANDLE, HANDLE)
    release_dc = signature(user, "ReleaseDC", C.c_int, HANDLE, HANDLE)
    memory_dc = signature(gdi, "CreateCompatibleDC", HANDLE, HANDLE)
    make_bitmap = signature(gdi, "CreateDIBSection", HANDLE, HANDLE,
                            C.POINTER(BitmapInfo), UINT, C.POINTER(HANDLE), HANDLE, DWORD)
    select_object = signature(gdi, "SelectObject", HANDLE, HANDLE, HANDLE)
    blit = signature(gdi, "BitBlt", BOOL, HANDLE, C.c_int, C.c_int, C.c_int, C.c_int,
                     HANDLE, C.c_int, C.c_int, DWORD)
    flush = signature(gdi, "GdiFlush", BOOL)
    delete_dc = signature(gdi, "DeleteDC", BOOL, HANDLE)
    delete_object = signature(gdi, "DeleteObject", BOOL, HANDLE)


def dpi_aware():
    if WIN:
        try:
            signature(user, "SetProcessDpiAwarenessContext", BOOL, HANDLE)(HANDLE(-4))
        except AttributeError:
            user.SetProcessDPIAware()


def down(vk):
    return WIN and bool(key_state(vk) & 0x8000)


def stop_key():
    return down(0x78) or down(0x1B)  # F9 or Escape


def control_chords():
    if not WIN or not down(0x11):
        return set()
    return {i for i in (5, 6, 7, 8, 10, 11) if down(0x6F + i)}


def movement_keys():
    # Called exclusively between Teach / Finish while the bound game has focus.
    return "".join(k for k in DIRECTIONS if down(ord(k)))


def game_in_front():
    if not WIN:
        return None
    hwnd = foreground()
    if not hwnd:
        return None
    cls, name = C.create_unicode_buffer(256), C.create_unicode_buffer(512)
    get_class(hwnd, cls, len(cls))
    get_title(hwnd, name, len(name))
    if cls.value.upper() == "FFXIVGAME" or name.value.strip().upper() in ("FINAL FANTASY XIV", "FFXIV"):
        return hwnd
    return None


def geometry(hwnd):
    rect, origin = Rect(), Point()
    if not get_client(hwnd, C.byref(rect)) or not to_screen(hwnd, C.byref(origin)):
        raise Halt("Cannot read the game window position.")
    return (origin.x, origin.y), (rect.right - rect.left, rect.bottom - rect.top)


def cursor():
    p = Point()
    if not get_cursor(C.byref(p)):
        raise Halt("Cannot read the cursor.")
    return p.x, p.y


def gray_patch(x, y):
    """Read only one 112 x 20 patch of visible desktop pixels, centered on a label."""
    dc = get_dc(None)
    if not dc:
        raise Halt("Screen unavailable. Use borderless or windowed mode.")
    mem = bmp = old = None
    try:
        mem = memory_dc(dc)
        header = BitmapInfo(40, WIDTH, -HEIGHT, 1, 32, 0)
        bits = HANDLE()
        bmp = make_bitmap(dc, C.byref(header), 0, C.byref(bits), None, 0)
        if not mem or not bmp or not bits.value:
            raise Halt("Could not allocate a screen sample.")
        old = select_object(mem, bmp)
        if not old or not blit(mem, 0, 0, WIDTH, HEIGHT, dc,
                               x-WIDTH//2, y-HEIGHT//2, 0x00CC0020) or not flush():
            raise Halt("Screen capture failed. Try borderless mode.")
        raw = C.string_at(bits, WIDTH*HEIGHT*4)
        return bytes((b*29 + g*150 + r*77) >> 8 for b, g, r in
                     zip(raw[::4], raw[1::4], raw[2::4]))
    finally:
        if old:
            select_object(mem, old)
        if bmp:
            delete_object(bmp)
        if mem:
            delete_dc(mem)
        release_dc(None, dc)


@dataclass(frozen=True)
class Window:
    hwnd: int
    origin: tuple
    size: tuple

    @classmethod
    def bind(cls):
        if not WIN:
            raise Halt("Live control needs Windows. Try the practice run.")
        hwnd = game_in_front()
        if not hwnd:
            raise Halt("Focus the FFXIV game window first.")
        return cls(hwnd, *geometry(hwnd))

    def guard(self):
        if stop_key():
            raise Halt("Stopped by F9 or Esc.")
        if game_in_front() != self.hwnd:
            raise Halt("Game lost focus. Run stopped.")
        if geometry(self.hwnd) != (self.origin, self.size):
            raise Halt("Game window moved or resized. Start again.")

    def point(self, xy):
        self.guard()
        x, y = xy
        if not (WIDTH//2 <= x <= self.size[0]-WIDTH//2 and HEIGHT//2 <= y <= self.size[1]-HEIGHT//2):
            raise Halt("Choose a label away from the window edge.")
        sx, sy = self.origin[0]+x, self.origin[1]+y
        if root_of(at_point(Point(sx, sy)), 2) != self.hwnd:
            raise Halt("An overlay covers the selected point. Clear the game window.")
        return sx, sy

    def locate(self):
        x, y = cursor()
        xy = x-self.origin[0], y-self.origin[1]
        self.point(xy)
        return xy

    def park(self, xy):
        expected = self.point(xy)
        if not set_cursor(*expected) or cursor() != expected:
            raise Halt("Could not place the cursor. Use the game's software cursor if needed.")

    def capture(self, xy):
        return Patch(*xy, gray_patch(*self.point(xy)))

    def sample(self, heading, item):
        result = Sample(self.size, self.capture(heading), self.capture(item))
        result.validate()
        self.guard()
        return result


# Set 1 scan codes for the small set of bindings exposed by the controls.
SCANS = {"W": 0x11, "A": 0x1e, "S": 0x1f, "D": 0x20, "Q": 0x10, "E": 0x12,
         "F12": 0x58, "F11": 0x57, "Num 0": 0x52,
         "Num 1": 0x4f, "Num 2": 0x50, "Num 3": 0x51,
         "F1": 0x3b, "F2": 0x3c, "F3": 0x3d, "F4": 0x3e,
         "1": 0x02, "2": 0x03, "3": 0x04, "4": 0x05, "5": 0x06}
BINDINGS = tuple(k for k in SCANS if k not in set(DIRECTIONS))


def key_event(key, up=False):
    v = Input()
    v.kind = 1
    v.data.keyboard = KeyInput(0, SCANS[key], 0x0008 | (0x0002 if up else 0), 0, 0)
    return v


def mouse_event(up=False):
    v = Input()
    v.kind = 0
    v.data.mouse = MouseInput(0, 0, 0, 0x0004 if up else 0x0002, 0, 0)
    return v


def send(event):
    if send_input(1, C.byref(event), C.sizeof(Input)) != 1:
        raise Halt("Windows did not accept input. Check the game and app privilege levels.")


class Live:
    def __init__(self, window, sample, stop):
        sample.validate()
        if window.size != sample.size:
            raise Halt("Window size changed. Teach both labels again.")
        self.window = window
        self.sample = sample
        self.stop = stop
        self.held = []
        self.mouse_held = False

    def guard(self):
        if self.stop.is_set():
            raise Halt("Stopped by user.")
        self.window.guard()

    def no_modifiers(self):
        if any(down(vk) for vk in (0x10, 0x11, 0x12, 0x5B, 0x5C)):
            raise Halt("Release Shift, Ctrl, Alt and Windows before input.")

    def prepare(self):
        self.guard()
        self.no_modifiers()
        self.window.park((self.sample.header.x, self.sample.header.y))

    def observe(self):
        self.guard()
        a, b = self.sample.header, self.sample.row
        panel = self.window.capture((a.x, a.y))
        row = self.window.capture((b.x, b.y))
        self.guard()
        if max(panel.pixels)-min(panel.pixels) < 4 and max(row.pixels)-min(row.pixels) < 4:
            raise Halt("Both screen samples are blank. Check borderless mode and overlays.")
        return View(correlation(a.pixels, panel.pixels), correlation(b.pixels, row.pixels))

    def press(self, key):
        self.guard()
        self.no_modifiers()
        if key in DIRECTIONS and down(ord(key)):
            raise Halt("Release the movement keys before following a route.")
        send(key_event(key))
        self.held.append(key)

    def release(self):
        # Always release our own keys, including after a loss of focus.
        failures = []
        if self.mouse_held:
            try:
                send(mouse_event(up=True))
                self.mouse_held = False
            except Halt as err:
                failures.append(str(err))
        for key in self.held[::-1]:
            try:
                send(key_event(key, up=True))
                self.held.remove(key)
            except Halt as err:
                failures.append(str(err))
        if failures:
            raise Halt("Input release failed. Tap and release the last movement key or mouse button.")

    def click(self):
        if not self.observe().matches:
            raise Halt("The selected row changed just before clicking.")
        self.no_modifiers()
        if down(1) or down(2):
            raise Halt("Release the mouse buttons and try again.")
        a, b = self.sample.header, self.sample.row
        self.window.park((b.x, b.y))
        time.sleep(0.060)
        self.guard()
        self.no_modifiers()
        if cursor() != self.window.point((b.x, b.y)):
            raise Halt("Cursor moved. No click sent.")
        # The row highlights under the cursor. Re-check its header and the label
        # again after hovering, allowing for the change in background brightness.
        current = self.observe()
        if current.header < MIN_MATCH or current.row < 0.78:
            raise Halt("The hovered label changed. No click sent. Capture the name again.")
        self.guard()
        if cursor() != self.window.point((b.x, b.y)):
            raise Halt("Cursor moved. No click sent.")
        send(mouse_event())
        self.mouse_held = True
        try:
            time.sleep(0.065)
        finally:
            self.release()
        self.guard()
        self.window.park((a.x, a.y))
