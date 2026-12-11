import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(script, home, *args):
    log = home / "systemctl.log"
    fake = home / "fake-systemctl"
    fake.write_text(f'#!/bin/sh\necho "$@" >> "{log}"\n')
    fake.chmod(0o755)
    env = {**os.environ, "HOME": str(home), "SYSTEMCTL": str(fake), "ALLOW_ROOT": "1"}
    env.pop("XDG_CONFIG_HOME", None)
    env.pop("XDG_DATA_HOME", None)
    out = subprocess.run(["bash", str(ROOT / script), *args], env=env,
                         capture_output=True, text=True, timeout=30)
    return out, (log.read_text() if log.exists() else "")


def test_install_places_files_and_enables_service(tmp_path):
    out, calls = run("install.sh", tmp_path)
    assert out.returncode == 0, out.stderr
    share = tmp_path / ".local/share/steam-remote"
    assert (share / "steam_remote.py").exists()
    assert (share / "web/index.html").exists()
    assert (share / "uninstall.sh").exists()
    unit = (tmp_path / ".config/systemd/user/steam-remote.service").read_text()
    assert "--port 8765" in unit and "Nice=10" in unit and "@PORT@" not in unit
    assert "--auto-update" in unit
    assert "--user enable steam-remote.service" in calls
    assert "--user restart steam-remote.service" in calls
    token = (tmp_path / ".config/steam-remote/token").read_text().strip()
    assert f":8765/?k={token}" in out.stdout


def test_uninstall_removes_files_keeps_token(tmp_path):
    run("install.sh", tmp_path)
    out, calls = run("uninstall.sh", tmp_path)
    assert out.returncode == 0, out.stderr
    assert not (tmp_path / ".local/share/steam-remote").exists()
    assert not (tmp_path / ".config/systemd/user/steam-remote.service").exists()
    assert (tmp_path / ".config/steam-remote/token").exists()
    assert "--user disable --now steam-remote.service" in calls
    run("uninstall.sh", tmp_path, "--purge")
    assert not (tmp_path / ".config/steam-remote").exists()


def test_get_script_downloads_and_installs(tmp_path):
    import tarfile
    # Same layout as GitHub's main.tar.gz: everything under steam-remote-main/
    tarball = tmp_path / "main.tar.gz"
    with tarfile.open(tarball, "w:gz") as tar:
        for name in ("steam_remote.py", "install.sh", "uninstall.sh", "steam-remote.service", "web"):
            tar.add(ROOT / name, arcname=f"steam-remote-main/{name}")
    home = tmp_path / "home"
    home.mkdir()
    os.environ["STEAM_REMOTE_URL"] = f"file://{tarball}"
    os.environ["STEAM_REMOTE_SHA"] = "a" * 40
    try:
        out, calls = run("get.sh", home)
    finally:
        del os.environ["STEAM_REMOTE_URL"], os.environ["STEAM_REMOTE_SHA"]
    assert out.returncode == 0, out.stderr
    assert (home / ".local/share/steam-remote/web/index.html").exists()
    assert "--user restart steam-remote.service" in calls
    assert ":8765/?k=" in out.stdout
    # remembers which GitHub version is installed, for the auto-updater
    assert (home / ".local/share/steam-remote/VERSION").read_text().strip() == "a" * 40
