`timescale 1ns/1ps
module tb_vga_frame_writer_full_rate;
    reg clk=0, reset_n=0, frame_start=0, pixel_valid=0, frame_done=0, write_ready=0;
    reg [23:0] pixel_rgb=0;
    wire write_valid;
    wire [31:0] write_addr, write_data;
    wire frame_complete, overflow, frame_start_rejected;
    wire [31:0] frame_pixel_count;
    wire [2:0] fifo_level;
    integer received=0, errors=0, i;
    reg [31:0] got_addr [0:4];
    reg [31:0] got_data [0:4];
    reg [23:0] expected [0:4];

    always #5 clk=~clk;
    vga_frame_writer #(.FIFO_ADDR_BITS(2),.FRAME_BASE_ADDR(32'h0000_4000)) dut (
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
            if(received<5) begin
                got_addr[received]=write_addr;
                got_data[received]=write_data;
            end
            received=received+1;
        end
    end

    task send_pixel(input [23:0] value);
        begin
            @(negedge clk); pixel_valid=1; pixel_rgb=value;
            @(negedge clk); pixel_valid=0;
        end
    endtask

    initial begin
        expected[0]=24'h102030;
        expected[1]=24'h405060;
        expected[2]=24'h708090;
        expected[3]=24'ha0b0c0;
        expected[4]=24'hd0e0f0;

        repeat(3) @(negedge clk);
        reset_n=1;

        // Fill the four-entry FIFO while the downstream memory is stalled.
        @(negedge clk); frame_start=1; pixel_valid=1; pixel_rgb=expected[0];
        @(negedge clk); frame_start=0; pixel_valid=0;
        send_pixel(expected[1]);
        send_pixel(expected[2]);
        send_pixel(expected[3]);
        if(fifo_level!=4 || overflow) begin
            $display("FAIL: expected full FIFO, level=%0d overflow=%b",fifo_level,overflow);
            $fatal(1);
        end

        // At full capacity, a simultaneous pop must make room for this push.
        @(negedge clk); write_ready=1; pixel_valid=1; pixel_rgb=expected[4];
        @(negedge clk); pixel_valid=0;
        if(fifo_level!=4 || overflow || frame_pixel_count!=5) begin
            $display("FAIL: full simultaneous pop/push level=%0d overflow=%b pixels=%0d",
                     fifo_level,overflow,frame_pixel_count);
            $fatal(1);
        end

        @(negedge clk); frame_done=1;
        @(negedge clk); frame_done=0;
        wait(frame_complete==1'b1);
        @(negedge clk);

        if(received!=5) errors=errors+1;
        for(i=0;i<5;i=i+1) begin
            if(got_addr[i] !== (32'h0000_4000+i*4)) errors=errors+1;
            if(got_data[i] !== {8'h00,expected[i]}) errors=errors+1;
        end
        if(fifo_level!=0 || frame_pixel_count!=5 || overflow || frame_start_rejected)
            errors=errors+1;
        if(errors!=0) begin
            $display("FAIL: full-rate FIFO test errors=%0d received=%0d",errors,received);
            $fatal(1);
        end
        $display("PASS: FIFO sustained simultaneous pop/push at full capacity");
        $finish;
    end

    initial begin
        #100000;
        $display("FAIL: full-rate FIFO test timeout");
        $fatal(1);
    end
endmodule
