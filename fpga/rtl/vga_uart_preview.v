// Уменьшенный кадр RGB24 из уже оцифрованного VGA, без внешней DDR.
// Все входы синхронны clk; частота UART определяется частотой clk.
module vga_uart_preview #(
    parameter integer WIDTH = 640, HEIGHT = 480, STEP = 8,
    parameter integer CLK_HZ = 25175000, BAUD = 2000000
) (
    input wire clk, reset_n,
    input wire pixel_valid, frame_start, frame_done,
    input wire [9:0] x, y,
    input wire [7:0] r, g, b,
    output wire uart_tx
);
    localparam integer W = WIDTH / STEP, H = HEIGHT / STEP, N = W * H;
    localparam [31:0] LENGTH = N * 3;
    localparam integer DIV = CLK_HZ / BAUD;
    localparam integer REM = CLK_HZ % BAUD;
    localparam integer FW = (BAUD > 1) ? $clog2(BAUD) : 1;
    localparam integer DW = $clog2(DIV + 1);

    localparam [2:0] IDLE=0, CAPTURE=1, HEADER=2, FETCH=3, PAYLOAD=4;
    reg [2:0] state;
    reg [23:0] pixels [0:N-1];
    reg [23:0] word_out;
    integer captured, pos, expected_x, expected_y;
    reg [31:0] full_count, crc, sequence_id;
    reg [4:0] header_pos;
    reg [1:0] channel_pos;
    reg [9:0] uart_shift;
    reg [3:0] uart_left;
    reg [DW-1:0] uart_ticks;
    reg [FW-1:0] uart_frac;
    wire [FW:0] uart_frac_next = {1'b0, uart_frac} + REM;

    task automatic start_uart(input [7:0] data);
        begin
            uart_shift <= {1'b1, data, 1'b0};
            uart_left <= 10;
            uart_ticks <= DIV - 1;
            uart_frac <= REM;
        end
    endtask

    wire pick = pixel_valid && (x % STEP == 0) && (y % STEP == 0);
    wire first_ok = pixel_valid && x == 0 && y == 0;
    wire more_ok = pick && (captured < N) && x == expected_x && y == expected_y;
    wire write_first = state == IDLE && frame_start && first_ok;
    wire write_more = state == CAPTURE && !frame_done && !frame_start && more_ok;
    assign uart_tx = uart_shift[0];

    function automatic [31:0] crc_byte(input [31:0] seed, input [7:0] value);
        integer i;
        reg [31:0] c;
        begin
            c = seed ^ {24'b0, value};
            for (i = 0; i < 8; i = i + 1)
                c = (c >> 1) ^ (c[0] ? 32'hedb88320 : 32'b0);
            crc_byte = c;
        end
    endfunction

    function automatic [7:0] header_byte(input [4:0] idx);
        begin
            case (idx)
                0: header_byte = 8'haa; 1: header_byte = 8'h55;
                2, 3: header_byte = 8'h01; // protocol v1, FRAME
                4: header_byte = 8'd26;
                6, 7, 8, 9: header_byte = LENGTH >> ((idx - 6) * 8);
                10,11,12,13: header_byte = sequence_id >> ((idx - 10) * 8);
                14,18: header_byte = W & 255;
                15,19: header_byte = W >> 8;
                16: header_byte = H & 255;
                17: header_byte = H >> 8;
                20: header_byte = 8'h02; // RGB24
                22,23,24,25: header_byte = (~crc) >> ((idx - 22) * 8);
                default: header_byte = 0;
            endcase
        end
    endfunction

    // Синхронное чтение памяти; захват и отправка никогда не идут одновременно.
    always @(posedge clk) begin
        if (reset_n && write_first) pixels[0] <= {r,g,b};
        else if (reset_n && write_more) pixels[captured] <= {r,g,b};
        if (state == FETCH) word_out <= pixels[pos];
    end

    always @(posedge clk or negedge reset_n) begin
        if (!reset_n) begin
            state <= IDLE; captured <= 0; pos <= 0;
            expected_x <= 0; expected_y <= 0; full_count <= 0;
            crc <= 32'hffffffff; sequence_id <= 0;
            header_pos <= 0; channel_pos <= 0;
            uart_shift <= 10'h3ff; uart_left <= 0; uart_ticks <= 0; uart_frac <= 0;
        end else begin
            if (uart_left != 0) begin
                if (uart_ticks == 0) begin
                    uart_shift <= {1'b1, uart_shift[9:1]};
                    uart_left <= uart_left - 1'b1;
                    // Чередуем 12 и 13 тактов вместо округления каждого бита.
                    if (uart_frac_next >= BAUD) begin
                        uart_ticks <= DIV;
                        uart_frac <= uart_frac_next - BAUD;
                    end else begin
                        uart_ticks <= DIV - 1;
                        uart_frac <= uart_frac_next;
                    end
                end else uart_ticks <= uart_ticks - 1'b1;
            end
            case (state)
                IDLE: if (frame_start && first_ok) begin
                    captured <= 1; full_count <= 1;
                    expected_x <= (W == 1) ? 0 : STEP;
                    expected_y <= (W == 1) ? STEP : 0;
                    crc <= crc_byte(crc_byte(crc_byte(32'hffffffff,r),g),b);
                    state <= CAPTURE;
                end
                CAPTURE: if (frame_done) begin
                    if (captured == N && full_count == WIDTH * HEIGHT) begin
                        header_pos <= 0;
                        state <= HEADER;
                    end else state <= IDLE;
                end else if (frame_start || (pick && !more_ok)) begin
                    state <= IDLE;
                end else begin
                    if (pixel_valid) full_count <= full_count + 1'b1;
                    if (more_ok) begin
                        captured <= captured + 1;
                        if (expected_x == (W-1)*STEP) begin
                            expected_x <= 0;
                            expected_y <= expected_y + STEP;
                        end else expected_x <= expected_x + STEP;
                        crc <= crc_byte(crc_byte(crc_byte(crc,r),g),b);
                    end
                end
                HEADER: if (uart_left == 0) begin
                    start_uart(header_byte(header_pos));
                    if (header_pos == 25) begin
                        pos <= 0; channel_pos <= 0; state <= FETCH;
                    end else header_pos <= header_pos + 1'b1;
                end
                FETCH: state <= PAYLOAD;
                PAYLOAD: if (uart_left == 0) begin
                    case (channel_pos)
                        0: start_uart(word_out[23:16]);
                        1: start_uart(word_out[15:8]);
                        2: start_uart(word_out[7:0]);
                        default: start_uart(8'h00);
                    endcase
                    if (channel_pos == 2) begin
                        if (pos == N-1) begin
                            sequence_id <= sequence_id + 1'b1;
                            state <= IDLE;
                        end else begin
                            pos <= pos + 1; channel_pos <= 0; state <= FETCH;
                        end
                    end else channel_pos <= channel_pos + 1'b1;
                end
                default: state <= IDLE;
            endcase
        end
    end
endmodule
