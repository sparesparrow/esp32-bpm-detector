#!/bin/bash
# Source this file to resolve the OpenOCD binary for ESP32-S3 JTAG.
# Sets OPENOCD_BIN, and exports OPENOCD_SCRIPTS only when PlatformIO's openocd-esp32
# binary exists, so a system openocd never loads the fork's Tcl scripts.
# Returns 1 when no openocd is found.

_pio_openocd="${PLATFORMIO_CORE_DIR:-$HOME/.platformio}/packages/tool-openocd-esp32"
OPENOCD_BIN=""
if [ -x "$_pio_openocd/bin/openocd" ]; then
    OPENOCD_BIN="$_pio_openocd/bin/openocd"
    export OPENOCD_SCRIPTS="$_pio_openocd/share/openocd/scripts"
else
    # Drop a scripts path left over from the PlatformIO package; keep any other one.
    case "${OPENOCD_SCRIPTS:-}" in "$_pio_openocd"/*) unset OPENOCD_SCRIPTS ;; esac
    OPENOCD_BIN=$(command -v openocd 2>/dev/null || true)
fi
unset _pio_openocd
[ -n "$OPENOCD_BIN" ]
