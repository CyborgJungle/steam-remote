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
