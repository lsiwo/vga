# FPGA capture pipeline

This folder contains synthesizable RTL blocks and self-checking simulation testbenches.

## Active-video crop core

The core samples 8-bit RGB inputs on a supplied pixel clock, aligns active-low HSYNC/VSYNC through two flip-flops, crops the 640x480 active window, and emits pixel coordinates plus frame markers.

The pixel clock is external. The module does not recover the VGA clock or sample analog RGB itself.

## Integrated capture pipeline

vga_capture_pipeline wires the active-video crop core to vga_frame_writer. Its input is already digitized RGB plus pixel clock and sync. Its output is a generic memory-controller write handshake.

## Frame writer

vga_frame_writer queues cropped 24-bit pixels in a synchronous FIFO and exposes:

- write_valid / write_ready
- write_addr (byte address, increments by 4)
- write_data (0x00RRGGBB)
- frame_complete after the final queued write has been accepted (also pulses for invalid frames)
- frame_ok pulses with frame_complete only for a nonempty frame without dropped pixels of the configured length; the integrated pipeline bounds writes to H_ACTIVE × V_ACTIVE
- overflow and frame_start_rejected error flags
- frame_pixel_count for the current/last frame

The crop core closes an interrupted capture when VSYNC arrives early. Consumers must publish/read out only frames with frame_ok. A memory controller that accepts writes before making them visible still needs its own completion fence.

A rejected overlapping frame_start does not abort the frame currently being captured. A new frame is accepted only when capture is inactive and all queued writes from the previous frame have drained.

The writer uses a single clock domain. clk, pixel_valid, and the memory-controller handshake must be synchronous to the same clock. A real DDR/SDRAM controller in another clock domain needs an asynchronous FIFO or a clock-domain bridge; do not wire unrelated clocks directly.

This is not a DDR3 controller. A production integration must connect it to a verified DDR3 controller, implement ping-pong frame buffers and ensure the FIFO cannot overflow at the selected memory bandwidth.

## Low-resolution UART preview

`vga_uart_top.v` uses the crop core with a separate small frame buffer and UART output. See [integration and test instructions](../docs/UART-PREVIEW.md).

## Simulation

Install Icarus Verilog and run:

    iverilog -g2012 -Wall -o tb_capture tb/tb_vga_capture_core.v rtl/vga_capture_core.v
    vvp tb_capture
    iverilog -g2012 -Wall -o tb_writer tb/tb_vga_frame_writer.v rtl/vga_frame_writer.v
    vvp tb_writer
    iverilog -g2012 -Wall -o tb_writer_overflow tb/tb_vga_frame_writer_overflow.v rtl/vga_frame_writer.v
    vvp tb_writer_overflow
    iverilog -g2012 -Wall -o tb_writer_overlap tb/tb_vga_frame_writer_overlap.v rtl/vga_frame_writer.v
    vvp tb_writer_overlap
    iverilog -g2012 -Wall -o tb_writer_full_rate tb/tb_vga_frame_writer_full_rate.v rtl/vga_frame_writer.v
    vvp tb_writer_full_rate
    iverilog -g2012 -Wall -o tb_pipeline tb/tb_vga_capture_pipeline.v rtl/vga_capture_pipeline.v rtl/vga_capture_core.v rtl/vga_frame_writer.v
    vvp tb_pipeline
    iverilog -g2012 -Wall -o tb_vga_640x480 tb/tb_vga_capture_640x480.v rtl/vga_capture_pipeline.v rtl/vga_capture_core.v rtl/vga_frame_writer.v
    vvp tb_vga_640x480

    iverilog -g2012 -Wall -o tb_recovery tb/tb_vga_capture_recovery.v rtl/vga_capture_pipeline.v rtl/vga_capture_core.v rtl/vga_frame_writer.v
    vvp tb_recovery

The recovery test checks that overflow and truncated frames are rejected without poisoning the next frame. The reduced tests check control logic. The 640x480 test drives standard 800x525 timing and checks 307,200 active RGB writes in simulation. All tests use synthetic digital signals; they do not validate analog VGA front-end, clock recovery, DDR3 hardware or a physical board.
