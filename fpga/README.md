# FPGA capture core

Параметризуемый synchronous active-video capture core и self-checking testbench.

- RGB ADC outputs: 8 bit/channel, synchronous to pixel_clk.
- HSYNC/VSYNC: active-low, aligned to pixel_clk before entering the core.
- Cropping: 640x480 active window for standard 640x480@60 timing.
- Outputs: pixel_valid, pixel_x/y, RGB, frame_start/frame_done, captured_pixels.

## Clock recovery is external

Модуль не восстанавливает pixel clock. Для реальной платы нужны три одновременных видеоканала ADC, подходящий clock/PLL, корректные IO-levels и frame buffer. Не подключайте аналоговый VGA напрямую к FPGA.

Default timing: 25.175 MHz; horizontal 96 sync + 48 back porch + 640 active + 16 front porch = 800 clocks; vertical 2 sync + 33 back porch + 480 active + 10 front porch = 525 lines.

## Simulation

Install Icarus Verilog:

    iverilog -g2012 -o tb_capture tb/tb_vga_capture_core.v rtl/vga_capture_core.v
    vvp tb_capture

Testbench uses a reduced timing profile. Board-specific pin constraints and top-level are deferred until the exact FPGA board and ADC module are selected.
