# GDB init for ESP32-S3 JTAG. Pass the ELF on the command line:
#   xtensa-esp32s3-elf-gdb -x gdbinit .pio/build/esp32-s3/firmware.elf
target remote :3333
set remote hardware-watchpoint-limit 2
mon reset halt
maintenance flush register-cache

# dumplogs: print the firmware's JTAG log buffer (logBuffer/logCount in src/main.cpp)
# and save the same lines to .cursor/debug.log.
define dumplogs
    set logging file .cursor/debug.log
    set logging overwrite on
    set logging on
    set $i = 0
    set $count = logCount
    if $count > 100
        set $count = 100
    end
    while $i < $count
        if logBuffer[$i].valid
            printf "%s\n", logBuffer[$i].data
        end
        set $i = $i + 1
    end
    set logging off
end
document dumplogs
Print the firmware's JTAG log buffer and save it to .cursor/debug.log.
end

thb app_main
c
