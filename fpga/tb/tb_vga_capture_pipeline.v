`timescale 1ns/1ps
module tb_vga_capture_pipeline;
    localparam integer HS=4, HB=2, HA=8, HT=16;
    localparam integer VS=1, VB=1, VA=4, VT=8;
    reg clk=0, reset_n=0, hsync_n=1, vsync_n=1;
    reg [7:0] red=8'h12, green=8'h34, blue=8'h56;
    reg write_ready=1;
    wire write_valid;
    wire [31:0] write_addr, write_data;
    wire frame_complete, overflow, frame_start_rejected;
    wire [31:0] frame_pixel_count;
    wire [6:0] fifo_level;
    integer received=0, errors=0, line, col, timeout_cycles=0;

    always #5 clk=~clk;
    vga_capture_pipeline #(
        .H_SYNC(HS),.H_BACK_PORCH(HB),.H_ACTIVE(HA),.V_SYNC(VS),
        .V_BACK_PORCH(VB),.V_ACTIVE(VA),.H_TOTAL(HT),
        .FIFO_ADDR_BITS(6),.FRAME_BASE_ADDR(32'h0020_0000)
    ) dut (
        .pixel_clk(clk),.reset_n(reset_n),.hsync_n(hsync_n),.vsync_n(vsync_n),
        .red(red),.green(green),.blue(blue),
        .write_valid(write_valid),.write_ready(write_ready),
        .write_addr(write_addr),.write_data(write_data),
        .frame_complete(frame_complete),.overflow(overflow),
        .frame_start_rejected(frame_start_rejected),
        .frame_pixel_count(frame_pixel_count),.fifo_level(fifo_level)
    );

    always @(posedge clk) begin
        if(write_valid && write_ready) begin
            if(write_addr !== (32'h0020_0000 + received*4)) errors=errors+1;
            if(write_data !== 32'h0012_3456) errors=errors+1;
            received=received+1;
        end
        timeout_cycles=timeout_cycles+1;
        if(timeout_cycles>2000) begin
            $display("FAIL: integration test timeout");
            $fatal(1);
        end
    end

    initial begin
        repeat(4) @(negedge clk);
        reset_n=1;
        vsync_n=0;
        repeat(2) @(negedge clk);
        vsync_n=1;
        repeat(2) @(negedge clk);

        for(line=0;line<VT;line=line+1) begin
            hsync_n=0;
            repeat(HS) @(negedge clk);
            hsync_n=1;
            for(col=HS;col<HT;col=col+1) @(negedge clk);
        end

        wait(frame_complete==1'b1);
        @(negedge clk);
        if(received != HA*VA) errors=errors+1;
        if(frame_pixel_count != HA*VA) errors=errors+1;
        if(overflow || frame_start_rejected || fifo_level!=0) errors=errors+1;
        if(errors!=0) begin
            $display("FAIL: %0d errors; pixels=%0d writes=%0d",errors,frame_pixel_count,received);
            $fatal(1);
        end
        $display("PASS: integrated crop + FIFO writer captured %0d pixels",received);
        $finish;
    end
endmodule
