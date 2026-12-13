# FPGA capture pipeline

This folder contains synthesizable RTL blocks and self-checking simulation testbenches.

## Active-video crop core

The core samples 8-bit RGB inputs on a supplied pixel clock, aligns active-low HSYNC/VSYNC through two flip-flops, crops the 640x480 active window, and emits pixel coordinates plus frame markers.

The pixel clock is external. The module does not recover the VGA clock or sample analog RGB itself.

## Frame writer

vga_frame_writer accepts the cropped 24-bit pixel stream and queues pixels in a small synchronous FIFO. It exposes a generic memory-controller handshake:

- write_valid / write_ready
- write_addr (byte address, increments by 4)
- write_data (0x00RRGGBB)
- frame_complete after the final queued write has been accepted
- overflow and frame_start_rejected error flags
- frame_pixel_count for the current/last frame

This is not a DDR3 controller. It is the boundary between the pixel pipeline and a board-specific memory subsystem. A production integration must connect it to a verified DDR3 controller, implement ping-pong frame buffers and ensure the FIFO cannot overflow at the selected memory bandwidth.

## Simulation

Install Icarus Verilog and run:

    iverilog -g2012 -Wall -o tb_capture tb/tb_vga_capture_core.v rtl/vga_capture_core.v
    vvp tb_capture
    iverilog -g2012 -Wall -o tb_writer tb/tb_vga_frame_writer.v rtl/vga_frame_writer.v
    vvp tb_writer
    iverilog -g2012 -Wall -o tb_writer_overflow tb/tb_vga_frame_writer_overflow.v rtl/vga_frame_writer.v
    vvp tb_writer_overflow

The tests use reduced timing profiles and synthetic pixels. They validate RTL logic only, not a physical VGA signal or DDR3 board.
