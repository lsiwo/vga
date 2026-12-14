#!/usr/bin/env sh
# Запускать с Python + Pillow, Icarus Verilog и vvp в PATH.
set -eu
cd "$(dirname "$0")/.."
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
iverilog -g2012 -s tb_vga_uart_top -o "$work/sim" \
    fpga/rtl/vga_capture_core.v fpga/rtl/vga_uart_preview.v fpga/rtl/vga_uart_top.v \
    fpga/tb/tb_vga_uart_top.v
vvp "$work/sim" "+out=$work/uart.bin"
python scripts/check_uart_preview.py "$work/uart.bin" "$@"
