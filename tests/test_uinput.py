import os
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import steam_remote as sr  # noqa: E402

EVENT = struct.Struct("llHHi")


class FakeKernel:
    """Records ioctls and captures bytes written to the device fd."""

    def __init__(self):
        self.ioctls = []
        self.r, self.w = os.pipe()
        os.set_blocking(self.r, False)

    def opener(self, path, flags):
        return self.w

    def ioctl(self, fd, req, arg=0):
        self.ioctls.append((req, arg))
        return 0

    def events(self):
        try:
            data = os.read(self.r, 1 << 16)
        except BlockingIOError:
            return []
        return [EVENT.unpack_from(data, i)[2:] for i in range(0, len(data), EVENT.size)]


def make():
    k = FakeKernel()
    dev = sr.UInputDevice(opener=k.opener, ioctl=k.ioctl)
    return k, dev


def test_create_sequence():
    k, dev = make()
    reqs = k.ioctls
    assert (sr.UI_SET_EVBIT, sr.EV_KEY) in reqs
    assert (sr.UI_SET_EVBIT, sr.EV_REL) in reqs
    assert (sr.UI_SET_EVBIT, sr.EV_SYN) in reqs
    assert (sr.UI_SET_KEYBIT, sr.BTN_LEFT) in reqs
    assert (sr.UI_SET_KEYBIT, 30) in reqs  # KEY_A
    assert (sr.UI_SET_RELBIT, sr.REL_WHEEL_HI_RES) in reqs
    setup = [i for i, (r, _) in enumerate(reqs) if r == sr.UI_DEV_SETUP]
    assert len(setup) == 1
    assert len(reqs[setup[0]][1]) == 92  # struct uinput_setup
    assert reqs[-1] == (sr.UI_DEV_CREATE, 0)


def test_emit_writes_24_byte_events():
    k, dev = make()
    dev.emit(sr.EV_REL, sr.REL_X, -5)
    dev.syn()
    assert EVENT.size == 24
    assert k.events() == [(sr.EV_REL, sr.REL_X, -5), (sr.EV_SYN, 0, 0)]


def test_close_releases_held():
    k, dev = make()
    dev.emit(sr.EV_KEY, 30, 1)
    dev.emit(sr.EV_KEY, sr.BTN_LEFT, 1)
    dev.emit(sr.EV_KEY, sr.BTN_LEFT, 0)
    k.events()
    dev.close()
    assert k.events() == [(sr.EV_KEY, 30, 0), (sr.EV_SYN, 0, 0)]
    assert k.ioctls[-1] == (sr.UI_DEV_DESTROY, 0)


def test_close_twice_is_safe():
    k, dev = make()
    dev.close()
    dev.close()
    assert [r for r, _ in k.ioctls].count(sr.UI_DEV_DESTROY) == 1
