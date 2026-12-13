// FIFO-backed pixel writer between vga_capture_core and a board-specific memory controller.
// Stores one pixel per 32-bit word as 0x00RRGGBB. write_ready is the memory
// controller's acceptance handshake; this module does not implement DDR3.
module vga_frame_writer #(
    parameter integer FIFO_ADDR_BITS = 10,
    parameter [31:0] FRAME_BASE_ADDR = 32'h0000_0000
) (
    input wire clk, input wire reset_n,
    input wire frame_start, input wire pixel_valid,
    input wire [23:0] pixel_rgb, input wire frame_done,
    output wire write_valid, input wire write_ready,
    output wire [31:0] write_addr, output wire [31:0] write_data,
    output reg frame_complete, output reg overflow,
    output reg frame_start_rejected,
    output reg [31:0] frame_pixel_count,
    output wire [FIFO_ADDR_BITS:0] fifo_level
);
    localparam integer FIFO_DEPTH = (1 << FIFO_ADDR_BITS);
    reg [31:0] fifo [0:FIFO_DEPTH-1];
    reg [FIFO_ADDR_BITS-1:0] wr_ptr, rd_ptr;
    reg [FIFO_ADDR_BITS:0] count;
    reg [31:0] address_reg;
    reg capture_active, frame_pending;

    wire pop = (count != 0) && write_ready;
    // A new frame may start only after the previous frame has fully drained.
    // Also reject starts during active capture, even if the FIFO happens to be empty.
    wire start_ok = frame_start && !capture_active && (count == 0) && !frame_pending;
    wire accept_pixel = pixel_valid && (capture_active || start_ok);
    wire push = accept_pixel && ((count < FIFO_DEPTH) || pop);

    assign write_valid = (count != 0);
    assign write_addr = address_reg;
    assign write_data = fifo[rd_ptr];
    assign fifo_level = count;

    always @(posedge clk or negedge reset_n) begin
        if (!reset_n) begin
            wr_ptr <= 0;
            rd_ptr <= 0;
            count <= 0;
            address_reg <= FRAME_BASE_ADDR;
            capture_active <= 1'b0;
            frame_pending <= 1'b0;
            frame_complete <= 1'b0;
            overflow <= 1'b0;
            frame_start_rejected <= 1'b0;
            frame_pixel_count <= 0;
        end else begin
            frame_complete <= 1'b0;
            if (frame_start) begin
                if (start_ok) begin
                    capture_active <= 1'b1;
                    address_reg <= FRAME_BASE_ADDR;
                    frame_pixel_count <= 0;
                end else begin
                    // Reject the new start without aborting the frame already in progress.
                    frame_start_rejected <= 1'b1;
                end
            end

            if (pixel_valid && (capture_active || start_ok)) begin
                if (push) begin
                    fifo[wr_ptr] <= {8'h00, pixel_rgb};
                    wr_ptr <= wr_ptr + 1'b1;
                    if (start_ok)
                        frame_pixel_count <= 1;
                    else
                        frame_pixel_count <= frame_pixel_count + 1'b1;
                end else begin
                    overflow <= 1'b1;
                end
            end

            if (pop) begin
                rd_ptr <= rd_ptr + 1'b1;
                address_reg <= address_reg + 4;
            end

            case ({push, pop})
                2'b10: count <= count + 1'b1;
                2'b01: count <= count - 1'b1;
                default: count <= count;
            endcase

            if (frame_done) begin
                capture_active <= 1'b0;
                frame_pending <= 1'b1;
            end
            if (frame_pending && count == 0) begin
                frame_complete <= 1'b1;
                frame_pending <= 1'b0;
            end
        end
    end
endmodule
