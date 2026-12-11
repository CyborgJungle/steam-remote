import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import steam_remote as sr  # noqa: E402


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def make(tmp_path, latest="bbb", installed="aaa"):
    if installed is not None:
        (tmp_path / "VERSION").write_text(installed + "\n")
    calls = {"fetch": 0, "update": 0}

    def fetch():
        calls["fetch"] += 1
        if isinstance(latest, Exception):
            raise latest
        return latest

    def run_update():
        calls["update"] += 1

    clock = Clock()
    up = sr.Updater(tmp_path / "VERSION", fetch_latest=fetch, run_update=run_update, clock=clock)
    return up, calls, clock


def test_updates_when_github_is_newer(tmp_path):
    up, calls, _ = make(tmp_path)
    assert asyncio.run(up.check()) is True
    assert calls == {"fetch": 1, "update": 1}


def test_no_update_when_current(tmp_path):
    up, calls, _ = make(tmp_path, latest="aaa", installed="aaa")
    assert asyncio.run(up.check()) is False
    assert calls == {"fetch": 1, "update": 0}


def test_checks_at_most_every_10_minutes(tmp_path):
    up, calls, clock = make(tmp_path, latest="aaa", installed="aaa")

    async def go():
        await up.check()
        clock.now += 599
        await up.check()
        clock.now += 2
        await up.check()
    asyncio.run(go())
    assert calls["fetch"] == 2


def test_offline_or_github_error_does_nothing(tmp_path):
    up, calls, _ = make(tmp_path, latest=OSError("offline"))
    assert asyncio.run(up.check()) is False
    assert calls["update"] == 0


def test_empty_answer_does_nothing(tmp_path):
    up, calls, _ = make(tmp_path, latest="")
    assert asyncio.run(up.check()) is False
    assert calls["update"] == 0


def test_missing_version_file_counts_as_outdated(tmp_path):
    up, calls, _ = make(tmp_path, installed=None)
    assert asyncio.run(up.check()) is True


def test_first_phone_connection_triggers_check(tmp_path):
    (tmp_path / "index.html").write_text("x")
    from test_server import FakeDev, WS, wait_for

    checks = []

    class FakeUpdater:
        async def check(self):
            checks.append(1)
            return False

    async def go():
        srv = sr.Server("t", tmp_path, device_factory=FakeDev, updater=FakeUpdater())
        await srv.start("127.0.0.1", 0)
        a = await WS.connect(srv.port, token="t")
        await wait_for(lambda: checks)
        b = await WS.connect(srv.port, token="t")
        await wait_for(lambda: srv.active == 2)
        srv.close()
    asyncio.run(asyncio.wait_for(go(), 5))
    assert checks == [1]  # only when the first phone connects
