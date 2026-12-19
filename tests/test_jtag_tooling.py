"""JTAG helper scripts and the device check. Offline: fake openocd binaries and a fake serial port."""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash") or "/bin/bash"


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fake_openocd(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\necho openocd\n")
    path.chmod(0o755)
    return path


def find_sh(home: Path, path: str, scripts: str = "") -> tuple[str, str, int]:
    env = {"HOME": str(home), "PATH": path}
    if scripts:
        env["OPENOCD_SCRIPTS"] = scripts
    out = subprocess.run([BASH, "-c", 'source scripts/find_openocd.sh; rc=$?; echo "$OPENOCD_BIN|${OPENOCD_SCRIPTS:-}|$rc"'],
                         cwd=ROOT, env=env, capture_output=True, text=True, check=True).stdout.strip()
    binary, scr, rc = out.split("|")
    return binary, scr, int(rc)


@pytest.fixture
def system_bin(tmp_path: Path) -> Path:
    fake_openocd(tmp_path / "sys" / "openocd")
    return tmp_path / "sys"


def test_platformio_openocd_brings_its_own_scripts(tmp_path, system_bin):
    pio = tmp_path / "home" / ".platformio" / "packages" / "tool-openocd-esp32"
    fake_openocd(pio / "bin" / "openocd")
    binary, scripts, rc = find_sh(tmp_path / "home", f"{system_bin}:/usr/bin:/bin")
    assert rc == 0 and binary == str(pio / "bin" / "openocd")
    assert scripts == str(pio / "share" / "openocd" / "scripts")


def test_partial_platformio_package_falls_back_without_its_scripts(tmp_path, system_bin):
    pio = tmp_path / "home" / ".platformio" / "packages" / "tool-openocd-esp32"
    (pio / "share" / "openocd" / "scripts").mkdir(parents=True)   # no bin/openocd
    binary, scripts, rc = find_sh(tmp_path / "home", f"{system_bin}:/usr/bin:/bin",
                                  scripts=str(pio / "share" / "openocd" / "scripts"))
    assert rc == 0 and binary == str(system_bin / "openocd") and scripts == ""
    # A scripts path the user set for their own openocd is kept.
    _, kept, _ = find_sh(tmp_path / "home", f"{system_bin}:/usr/bin:/bin", scripts="/opt/my-openocd/scripts")
    assert kept == "/opt/my-openocd/scripts"


def test_no_openocd_fails(tmp_path):
    _, _, rc = find_sh(tmp_path, "/nonexistent")
    assert rc == 1


def test_deploy_script_uses_the_same_lookup(tmp_path, monkeypatch, system_bin):
    deploy = load("deploy_with_jtag", ROOT / "scripts" / "deploy_with_jtag.py")
    pio = tmp_path / "pio" / "packages" / "tool-openocd-esp32"
    monkeypatch.setenv("PLATFORMIO_CORE_DIR", str(tmp_path / "pio"))
    monkeypatch.setenv("PATH", str(system_bin))
    monkeypatch.setenv("OPENOCD_SCRIPTS", str(pio / "share" / "openocd" / "scripts"))
    binary, env = deploy.resolve_openocd()
    assert binary == str(system_bin / "openocd") and "OPENOCD_SCRIPTS" not in env
    fake_openocd(pio / "bin" / "openocd")
    binary, env = deploy.resolve_openocd()
    assert binary == str(pio / "bin" / "openocd")
    assert env["OPENOCD_SCRIPTS"] == str(pio / "share" / "openocd" / "scripts")


def test_debug_entry_points_name_the_built_elf_and_keep_dumplogs():
    gdbinit = (ROOT / "gdbinit").read_text()
    assert "define dumplogs" in gdbinit and "logBuffer[$i].data" in gdbinit
    body = gdbinit.split("define dumplogs")[1].split("\nend\n")[0]
    assert "dumplogs" not in body, "dumplogs must not call itself"
    envs = {line[5:-1] for line in (ROOT / "platformio.ini").read_text().splitlines() if line.startswith("[env:")}
    for script in ("start_jtag_debug.sh", "debug_jtag.sh"):
        text = (ROOT / script).read_text()
        assert "scripts/find_openocd.sh" in text and 'openocd -f' not in text.replace('"$OPENOCD_BIN" -f', "")
        assert 'ELF=".pio/build/esp32-s3/firmware.elf"' in text and "esp32-s3" in envs


def test_classic_esp32_envs_put_the_microphone_on_an_adc_pin():
    ini = (ROOT / "platformio.ini").read_text()
    for section in ini.split("[env:")[1:]:
        name = section.split("]")[0]
        if name.startswith("esp32-d0wd"):
            assert "-D MICROPHONE_PIN=36" in section, name
        else:
            assert "MICROPHONE_PIN" not in section, name
    assert "#ifndef MICROPHONE_PIN" in (ROOT / "src" / "config.h").read_text()


# ------------------------------------------------------------------------------- verify_device
class FakeSerial:
    def __init__(self, lines, events):
        self.lines, self.events, self.timeout = list(lines), events, 0.5
        self._dtr = self._rts = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def reset_input_buffer(self):
        self.events.append("flush")

    @property
    def rts(self):
        return self._rts

    @rts.setter
    def rts(self, v):
        self.events.append(f"rts={v}")

    @property
    def dtr(self):
        return self._dtr

    @dtr.setter
    def dtr(self, v):
        self.events.append(f"dtr={v}")

    def readline(self):
        return (self.lines.pop(0) + "\n").encode() if self.lines else b""


@pytest.fixture
def verify(monkeypatch):
    pytest.importorskip("serial")
    mod = load("verify_device", ROOT / "verify_device.py")
    monkeypatch.setattr(mod.time, "sleep", lambda s: None)

    def run(lines, *args):
        events, opened = [], []

        def factory(port, baud, timeout):
            opened.append(port)
            return FakeSerial(lines, events)
        monkeypatch.setattr(mod.serial, "Serial", factory)
        return mod.main(["--seconds", "0.05", *args]), events, opened
    return run


def test_verify_resets_then_reads_the_boot_log(verify):
    code, events, opened = verify(["ESP-ROM:esp32s3", "BPM detector ready"], "--port", "/dev/ttyUSB0")
    assert code == 0 and opened == ["/dev/ttyUSB0"]
    assert events[:4] == ["flush", "dtr=False", "rts=True", "rts=False"]


def test_verify_fails_without_output_and_on_boot_errors(verify):
    assert verify([])[0] == 2
    assert verify(["boot", "E (123) ERROR: ADC init failed"])[0] == 3
    code, events, _ = verify(["running"], "--no-reset")
    assert code == 0 and not any(e.startswith("rts") for e in events)
