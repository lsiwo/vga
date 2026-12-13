`timescale 1ns/1ps
module tb_vga_frame_writer;
    reg clk=0, reset_n=0, frame_start=0, pixel_valid=0, frame_done=0, write_ready=0;
    reg [23:0] pixel_rgb=0;
    wire write_valid;
    wire [31:0] write_addr, write_data;
    wire frame_complete, overflow, frame_start_rejected;
    wire [31:0] frame_pixel_count;
    wire [4:0] fifo_level;
    integer cycles=0, received=0, errors=0, i;
    reg [31:0] got_addr [0:8];
    reg [31:0] got_data [0:8];
    reg [23:0] expected;

    always #5 clk=~clk;
    always @(negedge clk) begin
        cycles=cycles+1;
        write_ready=((cycles % 4) != 0);
    end

    vga_frame_writer #(.FIFO_ADDR_BITS(4),.FRAME_BASE_ADDR(32'h0001_0000)) dut (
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
            if(received<9) begin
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

    task start_frame_with_pixel(input [23:0] value);
        begin
            @(negedge clk);
            frame_start=1; pixel_valid=1; pixel_rgb=value;
            @(negedge clk);
            frame_start=0; pixel_valid=0;
        end
    endtask

    initial begin
        repeat(3) @(negedge clk);
        reset_n=1;
        start_frame_with_pixel(24'h102030);
        send_pixel(24'h405060);
        send_pixel(24'h708090);
        send_pixel(24'ha0b0c0);
        send_pixel(24'hd0e0f0);
        send_pixel(24'h010203);
        send_pixel(24'h112233);
        send_pixel(24'h445566);
        @(negedge clk); frame_done=1;
        @(negedge clk); frame_done=0;
        wait(frame_complete==1'b1);
        @(negedge clk);

        if(received!=8) begin $display("FAIL expected 8 writes got %0d",received); $fatal(1); end
        for(i=0;i<8;i=i+1) begin
            case(i)
                0: expected=24'h102030;
                1: expected=24'h405060;
                2: expected=24'h708090;
                3: expected=24'ha0b0c0;
                4: expected=24'hd0e0f0;
                5: expected=24'h010203;
                6: expected=24'h112233;
                7: expected=24'h445566;
            endcase
            if(got_addr[i] !== (32'h0001_0000+i*4)) errors=errors+1;
            if(got_data[i] !== {8'h00,expected}) errors=errors+1;
        end
        if(frame_pixel_count!=8) errors=errors+1;

        // Start a second frame to prove the per-frame pixel counter resets.
        start_frame_with_pixel(24'habcdef);
        @(negedge clk); frame_done=1;
        @(negedge clk); frame_done=0;
        wait(frame_complete==1'b1);
        @(negedge clk);
        if(received!=9) errors=errors+1;
        if(got_addr[8] !== 32'h0001_0000) errors=errors+1;
        if(got_data[8] !== 32'h00abcdef) errors=errors+1;
        if(frame_pixel_count!=1) errors=errors+1;
        if(overflow || frame_start_rejected) errors=errors+1;
        if(errors!=0) begin
            $display("FAIL: %0d errors; overflow=%b rejected=%b",errors,overflow,frame_start_rejected);
            $fatal(1);
        end
        $display("PASS: FIFO writer preserved 9 RGB pixels across two frames");
        $finish;
    end

    initial begin
        #100000;
        $display("FAIL: test timeout");
        $fatal(1);
    end
endmodule
