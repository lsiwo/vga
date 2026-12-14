// Цифровой верхний уровень UART-прототипа 640×480 → 80×60.
// Плата, ADC и такт 25,175 МГц задаются вне этого модуля.
module vga_uart_top (
    input wire pixel_clk, reset_n, hsync_n, vsync_n,
    input wire [7:0] red, green, blue,
    output wire uart_tx
);
    wire valid, start_of_frame, end_of_frame;
    wire [9:0] x, y;
    wire [7:0] r, g, b;
    vga_capture_core capture (
        .pixel_clk(pixel_clk), .reset_n(reset_n),
        .hsync_n(hsync_n), .vsync_n(vsync_n),
        .red(red), .green(green), .blue(blue),
        .pixel_valid(valid), .pixel_x(x), .pixel_y(y),
        .pixel_red(r), .pixel_green(g), .pixel_blue(b),
        .frame_start(start_of_frame), .frame_done(end_of_frame),
        .captured_pixels()
    );
    vga_uart_preview preview (
        .clk(pixel_clk), .reset_n(reset_n), .pixel_valid(valid),
        .frame_start(start_of_frame), .frame_done(end_of_frame),
        .x(x), .y(y), .r(r), .g(g), .b(b), .uart_tx(uart_tx)
    );
endmodule
