// Integrated digital capture pipeline: ADC/sync pins -> active-video crop -> FIFO writer.
// The pixel clock, ADCs and memory controller are external board-specific blocks.
module vga_capture_pipeline #(
    parameter integer H_SYNC = 96,
    parameter integer H_BACK_PORCH = 48,
    parameter integer H_ACTIVE = 640,
    parameter integer V_SYNC = 2,
    parameter integer V_BACK_PORCH = 33,
    parameter integer V_ACTIVE = 480,
    parameter integer H_TOTAL = 800,
    parameter integer FIFO_ADDR_BITS = 10,
    parameter [31:0] FRAME_BASE_ADDR = 32'h0000_0000
) (
    input wire pixel_clk,
    input wire reset_n,
    input wire hsync_n,
    input wire vsync_n,
    input wire [7:0] red,
    input wire [7:0] green,
    input wire [7:0] blue,
    output wire write_valid,
    input wire write_ready,
    output wire [31:0] write_addr,
    output wire [31:0] write_data,
    output wire frame_complete,
    output wire overflow,
    output wire frame_start_rejected,
    output wire [31:0] frame_pixel_count,
    output wire [FIFO_ADDR_BITS:0] fifo_level,
    output wire frame_ok
);
    wire pixel_valid;
    wire [9:0] pixel_x, pixel_y;
    wire [7:0] pixel_red, pixel_green, pixel_blue;
    wire frame_start, frame_done;
    wire [31:0] captured_pixels;

    vga_capture_core #(
        .H_SYNC(H_SYNC),
        .H_BACK_PORCH(H_BACK_PORCH),
        .H_ACTIVE(H_ACTIVE),
        .V_SYNC(V_SYNC),
        .V_BACK_PORCH(V_BACK_PORCH),
        .V_ACTIVE(V_ACTIVE),
        .H_TOTAL(H_TOTAL)
    ) crop_core (
        .pixel_clk(pixel_clk),
        .reset_n(reset_n),
        .hsync_n(hsync_n),
        .vsync_n(vsync_n),
        .red(red),
        .green(green),
        .blue(blue),
        .pixel_valid(pixel_valid),
        .pixel_x(pixel_x),
        .pixel_y(pixel_y),
        .pixel_red(pixel_red),
        .pixel_green(pixel_green),
        .pixel_blue(pixel_blue),
        .frame_start(frame_start),
        .frame_done(frame_done),
        .captured_pixels(captured_pixels)
    );

    vga_frame_writer #(
        .FIFO_ADDR_BITS(FIFO_ADDR_BITS),
        .FRAME_BASE_ADDR(FRAME_BASE_ADDR),
        .EXPECTED_PIXELS(H_ACTIVE * V_ACTIVE)
    ) frame_writer (
        .clk(pixel_clk),
        .reset_n(reset_n),
        .frame_start(frame_start),
        .pixel_valid(pixel_valid),
        .pixel_rgb({pixel_red, pixel_green, pixel_blue}),
        .frame_done(frame_done),
        .write_valid(write_valid),
        .write_ready(write_ready),
        .write_addr(write_addr),
        .write_data(write_data),
        .frame_complete(frame_complete),
        .overflow(overflow),
        .frame_start_rejected(frame_start_rejected),
        .frame_pixel_count(frame_pixel_count),
        .fifo_level(fifo_level),
        .frame_ok(frame_ok)
    );
endmodule
