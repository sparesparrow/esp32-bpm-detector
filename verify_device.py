#!/usr/bin/env python3
"""Verify an ESP32 board boots and runs: reset it, capture the boot log, check it.

  verify_device.py [--port /dev/ttyACM1] [--seconds 5] [--no-reset]

Exit codes: 0 output seen and no error lines, 1 serial error, 2 no output, 3 error lines in the log.
Ports in platformio.ini: esp32-s3 /dev/ttyACM1, esp32-d0wd /dev/ttyUSB0.
"""
from __future__ import annotations

import argparse
import sys
import time

import serial

ERROR_MARKERS = ("ERROR", "FAIL", "Guru Meditation", "abort()", "panic")


def reset_board(ser: serial.Serial) -> None:
    """Pulse EN through RTS (DTR high keeps GPIO0 high, so the board boots the app, not the
    download mode). Works for the USB-UART auto-reset circuit and the ESP32-S3 USB Serial/JTAG."""
    ser.dtr = False
    ser.rts = True
    time.sleep(0.1)
    ser.rts = False


def capture(ser: serial.Serial, seconds: float) -> list[str]:
    lines: list[str] = []
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        raw = ser.readline()  # blocks up to ser.timeout, no busy loop
        line = raw.decode("utf-8", errors="ignore").strip()
        if line:
            print(line)
            lines.append(line)
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--port", default="/dev/ttyACM1", help="serial port (default /dev/ttyACM1, the esp32-s3 env)")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--seconds", type=float, default=5.0, help="how long to capture after reset")
    ap.add_argument("--no-reset", action="store_true", help="do not reset; read what the running firmware prints")
    a = ap.parse_args(argv)
    try:
        with serial.Serial(a.port, a.baud, timeout=0.5) as ser:
            print(f"✓ Serial connection established on {a.port}")
            ser.reset_input_buffer()
            if not a.no_reset:
                reset_board(ser)
            what = "running output" if a.no_reset else "boot log"
            print(f"\n--- Capturing {what} ({a.seconds:g} seconds) ---")
            lines = capture(ser, a.seconds)
    except serial.SerialException as e:
        print(f"✗ Serial error: {e}")
        return 1

    if not lines:
        print(f"\n✗ No output on {a.port}: wrong port, board not running, or wrong baud rate")
        return 2
    print("\n✓ Device is responsive and producing output")
    if any("BPM" in m or "detect" in m.lower() for m in lines):
        print("✓ BPM detection system is active")
    errors = [m for m in lines if any(k in m for k in ERROR_MARKERS)]
    if errors:
        print(f"✗ {len(errors)} error line(s) in the {'output' if a.no_reset else 'boot log'}:")
        for m in errors[:10]:
            print(f"   {m}")
        return 3
    print(f"✓ No errors in the {'output' if a.no_reset else 'boot log'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
