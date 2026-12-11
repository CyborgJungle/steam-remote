#!/usr/bin/env python3
"""Steam Remote: control a Linux desktop from a phone browser.

Python standard library only. Idle cost is zero: the process just sleeps in
the event loop until a phone sends something. A virtual mouse+keyboard
(/dev/uinput) exists only while at least one phone is connected.
"""
import fcntl
import os
import struct

# ---------------------------------------------------------------- uinput ---

EV_SYN, EV_KEY, EV_REL = 0, 1, 2
REL_X, REL_Y, REL_HWHEEL, REL_WHEEL = 0, 1, 6, 8
REL_WHEEL_HI_RES, REL_HWHEEL_HI_RES = 11, 12
BTN_LEFT, BTN_RIGHT, BTN_MIDDLE = 0x110, 0x111, 0x112
BUS_VIRTUAL = 0x06

UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_SET_RELBIT = 0x40045566
UI_DEV_SETUP = 0x405C5503
UI_DEV_CREATE = 0x5501
UI_DEV_DESTROY = 0x5502

_EVENT = struct.Struct("llHHi")  # struct input_event on 64-bit Linux


class UInputDevice:
    """One virtual device that is both a relative mouse and a full keyboard."""

    def __init__(self, path="/dev/uinput", opener=os.open, ioctl=fcntl.ioctl):
        self._ioctl = ioctl
        self.held = set()
        self.fd = opener(path, os.O_WRONLY | os.O_NONBLOCK)
        try:
            for ev in (EV_SYN, EV_KEY, EV_REL):
                ioctl(self.fd, UI_SET_EVBIT, ev)
            for code in list(range(1, 249)) + [BTN_LEFT, BTN_RIGHT, BTN_MIDDLE]:
                ioctl(self.fd, UI_SET_KEYBIT, code)
            for rel in (REL_X, REL_Y, REL_WHEEL, REL_HWHEEL, REL_WHEEL_HI_RES, REL_HWHEEL_HI_RES):
                ioctl(self.fd, UI_SET_RELBIT, rel)
            setup = struct.pack("HHHH80sI", BUS_VIRTUAL, 0x1209, 0x5354, 1, b"Steam Remote", 0)
            ioctl(self.fd, UI_DEV_SETUP, setup)
            ioctl(self.fd, UI_DEV_CREATE, 0)
        except BaseException:
            os.close(self.fd)
            raise

    def emit(self, etype, code, value):
        if etype == EV_KEY:
            (self.held.add if value else self.held.discard)(code)
        os.write(self.fd, _EVENT.pack(0, 0, etype, code, value))

    def syn(self):
        self.emit(EV_SYN, 0, 0)

    def close(self):
        if self.fd is None:
            return
        try:
            if self.held:
                for code in sorted(self.held):
                    self.emit(EV_KEY, code, 0)
                self.syn()
            self._ioctl(self.fd, UI_DEV_DESTROY, 0)
        finally:
            os.close(self.fd)
            self.fd = None

# --------------------------------------------------------------- actions ---

KEY_LEFTSHIFT = 42
KEYS = {
    "ESC": 1, "TAB": 15, "ENTER": 28, "BACKSPACE": 14, "SPACE": 57,
    "UP": 103, "DOWN": 108, "LEFT": 105, "RIGHT": 106, "SUPER": 125,
    "DELETE": 111, "HOME": 102, "END": 107,
}
BUTTONS = {"l": BTN_LEFT, "r": BTN_RIGHT, "m": BTN_MIDDLE}
MAX_DELTA = 2000
MAX_TEXT = 256
NOTCH = 120  # hi-res wheel units per classic wheel click


def _build_char_map():
    """US layout: character -> (keycode, needs_shift)."""
    m = {" ": (57, False), "\n": (28, False), "\t": (15, False)}
    rows = [
        (2, "1234567890-=", "!@#$%^&*()_+"),
        (16, "qwertyuiop[]", "QWERTYUIOP{}"),
        (30, "asdfghjkl;'`", 'ASDFGHJKL:"~'),
        (43, "\\zxcvbnm,./", "|ZXCVBNM<>?"),
    ]
    for first, plain, shifted in rows:
        for i, (p, s) in enumerate(zip(plain, shifted)):
            m[p] = (first + i, False)
            m[s] = (first + i, True)
    return m


CHAR_MAP = _build_char_map()


def _int(v):
    if type(v) is not int:
        raise ValueError("expected integer")
    return max(-MAX_DELTA, min(MAX_DELTA, v))


class Controller:
    """Turns phone messages (dicts) into input events on a device."""

    def __init__(self, dev):
        self.dev = dev
        self._wheel = [0, 0]  # leftover hi-res units: [vertical, horizontal]

    def handle(self, msg):
        if not isinstance(msg, dict):
            raise ValueError("message must be an object")
        handler = getattr(self, "_on_" + str(msg.get("t")), None)
        if handler is None:
            raise ValueError("unknown message type")
        handler(msg)

    def _on_m(self, msg):
        x, y = _int(msg.get("x")), _int(msg.get("y"))
        if x:
            self.dev.emit(EV_REL, REL_X, x)
        if y:
            self.dev.emit(EV_REL, REL_Y, y)
        self.dev.syn()

    def _button(self, msg):
        b = BUTTONS.get(msg.get("b"))
        if b is None:
            raise ValueError("unknown button")
        return b

    def _on_b(self, msg):
        b = self._button(msg)
        self.dev.emit(EV_KEY, b, 1 if msg.get("d") else 0)
        self.dev.syn()

    def _on_c(self, msg):
        self._tap(self._button(msg))

    def _on_s(self, msg):
        x, y = _int(msg.get("x")), _int(msg.get("y"))
        for i, (val, hi, lo) in enumerate(((y, REL_WHEEL_HI_RES, REL_WHEEL),
                                           (x, REL_HWHEEL_HI_RES, REL_HWHEEL))):
            if not val:
                continue
            self.dev.emit(EV_REL, hi, val)
            self._wheel[i] += val
            notches = int(self._wheel[i] / NOTCH)  # truncate toward zero
            if notches:
                self._wheel[i] -= notches * NOTCH
                self.dev.emit(EV_REL, lo, notches)
        self.dev.syn()

    def _on_k(self, msg):
        code = KEYS.get(msg.get("k"))
        if code is None:
            raise ValueError("unknown key")
        self._tap(code)

    def _on_txt(self, msg):
        s = msg.get("s")
        if not isinstance(s, str) or len(s) > MAX_TEXT:
            raise ValueError("bad text")
        for ch in s:
            hit = CHAR_MAP.get(ch)
            if hit is None:
                continue  # no key for it on a US keyboard: skip
            code, shift = hit
            if shift:
                self.dev.emit(EV_KEY, KEY_LEFTSHIFT, 1)
            self._tap(code)
            if shift:
                self.dev.emit(EV_KEY, KEY_LEFTSHIFT, 0)
                self.dev.syn()

    def _tap(self, code):
        self.dev.emit(EV_KEY, code, 1)
        self.dev.syn()
        self.dev.emit(EV_KEY, code, 0)
        self.dev.syn()
