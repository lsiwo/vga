// VGA active-video capture core.
// RGB ADC outputs must be synchronous to pixel_clk. This module does not
// recover/PLL the pixel clock; provide a clock phase-aligned to the source.
module vga_capture_core #(
    parameter integer H_SYNC = 96,
    parameter integer H_BACK_PORCH = 48,
    parameter integer H_ACTIVE = 640,
    parameter integer V_SYNC = 2,
    parameter integer V_BACK_PORCH = 33,
    parameter integer V_ACTIVE = 480,
    parameter integer H_TOTAL = 800
) (
    input wire pixel_clk, input wire reset_n,
    input wire hsync_n, input wire vsync_n,
    input wire [7:0] red, input wire [7:0] green, input wire [7:0] blue,
    output reg pixel_valid, output reg [9:0] pixel_x, output reg [9:0] pixel_y,
    output reg [7:0] pixel_red, output reg [7:0] pixel_green, output reg [7:0] pixel_blue,
    output reg frame_start, output reg frame_done,
    output reg [31:0] captured_pixels
);
    localparam integer H_ACTIVE_START = H_SYNC + H_BACK_PORCH;
    localparam integer H_ACTIVE_END = H_ACTIVE_START + H_ACTIVE;
    localparam integer V_ACTIVE_START = V_SYNC + V_BACK_PORCH;
    localparam integer V_ACTIVE_END = V_ACTIVE_START + V_ACTIVE;

    reg hsync_meta, hsync_sync, hsync_d;
    reg vsync_meta, vsync_sync, vsync_d;
    reg [7:0] red_d1, red_d2, green_d1, green_d2, blue_d1, blue_d2;
    reg [10:0] h_count, line_count;
    reg in_active_frame;
    wire hsync_fall = hsync_d && !hsync_sync;
    wire vsync_fall = vsync_d && !vsync_sync;

    always @(posedge pixel_clk or negedge reset_n) begin
        if (!reset_n) begin
            hsync_meta <= 1'b1; hsync_sync <= 1'b1; hsync_d <= 1'b1;
            vsync_meta <= 1'b1; vsync_sync <= 1'b1; vsync_d <= 1'b1;
            red_d1 <= 0; red_d2 <= 0; green_d1 <= 0; green_d2 <= 0;
            blue_d1 <= 0; blue_d2 <= 0;
            h_count <= 0; line_count <= 0; in_active_frame <= 1'b0;
            pixel_valid <= 1'b0; pixel_x <= 0; pixel_y <= 0;
            pixel_red <= 0; pixel_green <= 0; pixel_blue <= 0;
            frame_start <= 1'b0; frame_done <= 1'b0; captured_pixels <= 0;
        end else begin
            // Two-flop sync path; delay RGB by the same two clocks for alignment.
            hsync_meta <= hsync_n; hsync_sync <= hsync_meta; hsync_d <= hsync_sync;
            vsync_meta <= vsync_n; vsync_sync <= vsync_meta; vsync_d <= vsync_sync;
            red_d1 <= red; red_d2 <= red_d1;
            green_d1 <= green; green_d2 <= green_d1;
            blue_d1 <= blue; blue_d2 <= blue_d1;
            pixel_valid <= 1'b0; frame_start <= 1'b0; frame_done <= 1'b0;
            if (vsync_fall) begin
                // A new VSYNC can arrive before the last expected HSYNC.
                // Close the active frame so the writer can drain and recover.
                frame_done <= in_active_frame;
                line_count <= 0; h_count <= 0;
                in_active_frame <= 1'b0; captured_pixels <= 0;
            end else if (hsync_fall) begin
                h_count <= 0;
                if (line_count < 11'd2047) line_count <= line_count + 1'b1;
                if (in_active_frame && line_count == V_ACTIVE_END - 1) begin
                    frame_done <= 1'b1;
                    in_active_frame <= 1'b0;
                end
            end else begin
                if (h_count < H_TOTAL) h_count <= h_count + 1'b1;
                if (line_count == V_ACTIVE_START &&
                    h_count == H_ACTIVE_START && !in_active_frame) begin
                    in_active_frame <= 1'b1;
                    frame_start <= 1'b1;
                end
                if (line_count >= V_ACTIVE_START && line_count < V_ACTIVE_END &&
                    h_count >= H_ACTIVE_START && h_count < H_ACTIVE_END) begin
                    pixel_valid <= 1'b1;
                    pixel_x <= h_count - H_ACTIVE_START;
                    pixel_y <= line_count - V_ACTIVE_START;
                    pixel_red <= red_d2; pixel_green <= green_d2; pixel_blue <= blue_d2;
                    captured_pixels <= captured_pixels + 1'b1;
                end
            end
        end
    end
endmodule
