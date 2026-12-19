#!/bin/bash
# Start JTAG debugging session for ESP32-S3 using built-in USB JTAG

cd "$(dirname "$0")" || exit 1
LOG_FILE=".cursor/debug.log"
OPENOCD_CFG="openocd.cfg"
ELF=".pio/build/esp32-s3/firmware.elf"

echo "Starting JTAG debugging for ESP32-S3..."
echo "USB JTAG device: 303a:1001 (Espressif USB JTAG/serial debug unit)"

# PlatformIO's openocd-esp32 first; a system openocd needs ESP32-S3 support of its own.
if ! source scripts/find_openocd.sh; then
   echo "Error: OpenOCD not found."
   echo "Please install via: pio pkg install --global --tool tool-openocd-esp32"
   exit 1
fi

echo "Using OpenOCD: $OPENOCD_BIN"
if [ -n "${OPENOCD_SCRIPTS:-}" ]; then
   echo "Using scripts from: $OPENOCD_SCRIPTS"
else
   echo "Warning: system OpenOCD; it must provide board/esp32s3-builtin.cfg"
fi

# Clear log file
mkdir -p .cursor
: > "$LOG_FILE"

# Check if ESP32-S3 JTAG is connected
if ! lsusb | grep -q "303a:1001"; then
   echo "Warning: ESP32-S3 USB JTAG not detected."
   echo "Expected: ID 303a:1001 Espressif USB JTAG/serial debug unit"
fi

# Start OpenOCD
echo "Starting OpenOCD..."
"$OPENOCD_BIN" -f "$OPENOCD_CFG" > openocd.log 2>&1 &
OPENOCD_PID=$!

sleep 2

# Check if OpenOCD started
if ! kill -0 $OPENOCD_PID 2>/dev/null; then
   echo "Error: OpenOCD failed to start. Check openocd.log:"
   cat openocd.log
   exit 1
fi

echo "OpenOCD started (PID: $OPENOCD_PID)"
[ -f "$ELF" ] || echo "Warning: $ELF not built yet: pio run -e esp32-s3"
echo ""
echo "Next steps:"
echo "1. Connect GDB:"
echo "   xtensa-esp32s3-elf-gdb -x gdbinit $ELF"
echo "2. In GDB, 'dumplogs' prints the firmware's JTAG log buffer and saves it to $LOG_FILE"
echo ""
echo "OpenOCD is running. Press Ctrl+C to stop."

# Wait for interrupt
trap "kill $OPENOCD_PID 2>/dev/null; echo 'Stopped OpenOCD'; exit" INT TERM
wait
