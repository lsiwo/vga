`timescale 1ns/1ps
module tb_vga_frame_writer_overlap;
    reg clk=0, reset_n=0, frame_start=0, pixel_valid=0, frame_done=0, write_ready=1;
    reg [23:0] pixel_rgb=0;
    wire write_valid;
    wire [31:0] write_addr, write_data;
    wire frame_complete, overflow, frame_start_rejected;
    wire [31:0] frame_pixel_count;
    wire [2:0] fifo_level;
    integer received=0, errors=0;
    reg [31:0] got_addr [0:1];
    reg [31:0] got_data [0:1];

    always #5 clk=~clk;
    vga_frame_writer #(.FIFO_ADDR_BITS(2),.FRAME_BASE_ADDR(32'h0000_3000)) dut (
        .clk(clk),.reset_n(reset_n),.frame_start(frame_start),
        .pixel_valid(pixel_valid),.pixel_rgb(pixel_rgb),.frame_done(frame_done),
        .write_valid(write_valid),.write_ready(write_ready),
        .write_addr(write_addr),.write_data(write_data),
        .frame_complete(frame_complete),.overflow(overflow),
        .frame_start_rejected(frame_start_rejected),
        .frame_pixel_count(frame_pixel_count),.fifo_level(fifo_level)
    );

    always @(posedge clk) begin
        if(write_valid && write_ready) begin
            if(received<2) begin
                got_addr[received]=write_addr;
                got_data[received]=write_data;
            end
            received=received+1;
        end
    end

    task pulse_start;
        begin
            @(negedge clk); frame_start=1;
            @(negedge clk); frame_start=0;
        end
    endtask

    task send_pixel(input [23:0] value);
        begin
            @(negedge clk); pixel_valid=1; pixel_rgb=value;
            @(negedge clk); pixel_valid=0;
        end
    endtask

    initial begin
        repeat(3) @(negedge clk);
        reset_n=1;

        // Start a frame and let its first pixel drain immediately: FIFO is empty,
        // but the capture is still active and must not be restarted.
        @(negedge clk); frame_start=1; pixel_valid=1; pixel_rgb=24'h123456;
        @(negedge clk); frame_start=0; pixel_valid=0;
        pulse_start();
        if(!frame_start_rejected || !dut.capture_active) begin
            $display("FAIL: overlapping start aborted or was not rejected");
            $fatal(1);
        end

        // The original frame must continue accepting pixels after rejected start.
        send_pixel(24'habcdef);
        @(negedge clk); frame_done=1;
        @(negedge clk); frame_done=0;
        wait(frame_complete==1'b1);
        @(negedge clk);

        if(received!=2) errors=errors+1;
        if(got_addr[0] !== 32'h0000_3000 || got_data[0] !== 32'h00123456) errors=errors+1;
        if(got_addr[1] !== 32'h0000_3004 || got_data[1] !== 32'h00abcdef) errors=errors+1;
        if(frame_pixel_count!=2 || overflow || !frame_start_rejected) errors=errors+1;
        if(errors!=0) begin
            $display("FAIL: overlap recovery errors=%0d received=%0d count=%0d",errors,received,frame_pixel_count);
            $fatal(1);
        end
        $display("PASS: rejected overlapping start did not abort active frame");
        $finish;
    end

    initial begin
        #100000;
        $display("FAIL: overlap test timeout");
        $fatal(1);
    end
endmodule
