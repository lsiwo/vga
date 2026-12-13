`timescale 1ns/1ps
module tb_vga_frame_writer_overflow;
    reg clk=0, reset_n=0, frame_start=0, pixel_valid=0, frame_done=0, write_ready=0;
    reg [23:0] pixel_rgb=0;
    wire write_valid;
    wire [31:0] write_addr, write_data;
    wire frame_complete, overflow, frame_start_rejected;
    wire [31:0] frame_pixel_count;
    wire [2:0] fifo_level;
    integer received=0;

    always #5 clk=~clk;
    vga_frame_writer #(.FIFO_ADDR_BITS(2),.FRAME_BASE_ADDR(32'h0000_2000)) dut (
        .clk(clk),.reset_n(reset_n),.frame_start(frame_start),
        .pixel_valid(pixel_valid),.pixel_rgb(pixel_rgb),.frame_done(frame_done),
        .write_valid(write_valid),.write_ready(write_ready),
        .write_addr(write_addr),.write_data(write_data),
        .frame_complete(frame_complete),.overflow(overflow),
        .frame_start_rejected(frame_start_rejected),
        .frame_pixel_count(frame_pixel_count),.fifo_level(fifo_level)
    );

    always @(posedge clk)
        if(write_valid && write_ready) received=received+1;

    task send_pixel(input [23:0] value);
        begin
            @(negedge clk); pixel_valid=1; pixel_rgb=value;
            @(negedge clk); pixel_valid=0;
        end
    endtask

    initial begin
        repeat(3) @(negedge clk);
        reset_n=1;
        @(negedge clk); frame_start=1; pixel_valid=1; pixel_rgb=24'h010101;
        @(negedge clk); frame_start=0; pixel_valid=0;
        send_pixel(24'h020202);
        send_pixel(24'h030303);
        send_pixel(24'h040404);
        send_pixel(24'h050505); // FIFO is full: this pixel must be dropped.
        @(negedge clk);
        if(!overflow || fifo_level!=4 || frame_pixel_count!=4) begin
            $display("FAIL: overflow behavior incorrect");
            $fatal(1);
        end

        // A new frame cannot reuse the same memory window while old writes remain.
        frame_start=1;
        @(negedge clk); frame_start=0;
        if(!frame_start_rejected) begin
            $display("FAIL: overlapping frame start was not rejected");
            $fatal(1);
        end

        frame_done=1;
        @(negedge clk); frame_done=0;
        if(frame_complete) begin
            $display("FAIL: frame marked complete before memory accepted writes");
            $fatal(1);
        end

        write_ready=1;
        wait(frame_complete==1'b1);
        @(negedge clk);
        if(received!=4 || fifo_level!=0) begin
            $display("FAIL: expected 4 drained writes, got %0d, fifo=%0d",received,fifo_level);
            $fatal(1);
        end
        if(!overflow || !frame_start_rejected) begin
            $display("FAIL: sticky error flags lost");
            $fatal(1);
        end
        $display("PASS: FIFO overflow and overlapping frame start are flagged");
        $finish;
    end

    initial begin
        #100000;
        $display("FAIL: test timeout");
        $fatal(1);
    end
endmodule
