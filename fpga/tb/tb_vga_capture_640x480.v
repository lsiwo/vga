`timescale 1ns/1ps
module tb_vga_capture_640x480;
    localparam integer HS=96, HB=48, HA=640, HF=16, HT=800;
    localparam integer VS=2, VB=33, VA=480, VF=10, VT=525;
    localparam integer EXPECTED_PIXELS=HA*VA;
    reg clk=0, reset_n=0, hsync_n=1, vsync_n=1;
    reg [7:0] red=8'h12, green=8'h34, blue=8'h56;
    reg write_ready=1;
    wire write_valid;
    wire [31:0] write_addr, write_data;
    wire frame_complete, overflow, frame_start_rejected;
    wire [31:0] frame_pixel_count;
    wire [10:0] fifo_level;
    integer writes=0, errors=0, line, col, start_seen=0, done_seen=0;
    reg complete_seen=0;

    always #5 clk=~clk;
    vga_capture_pipeline #(
        .H_SYNC(HS),.H_BACK_PORCH(HB),.H_ACTIVE(HA),.V_SYNC(VS),
        .V_BACK_PORCH(VB),.V_ACTIVE(VA),.H_TOTAL(HT),
        .FIFO_ADDR_BITS(10),.FRAME_BASE_ADDR(32'h0100_0000)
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
            if(write_addr !== (32'h0100_0000 + writes*4)) errors=errors+1;
            if(write_data !== 32'h0012_3456) errors=errors+1;
            writes=writes+1;
        end
        if(dut.frame_start) start_seen=start_seen+1;
        if(dut.frame_done) done_seen=done_seen+1;
        if(frame_complete) complete_seen=1;
    end

    task tick;
        begin @(posedge clk); #1; end
    endtask

    initial begin
        repeat(4) tick();
        reset_n=1;
        vsync_n=0;
        repeat(4) tick();

        // Standard 525-line timing: HSYNC continues during the two VSYNC lines.
        for(line=0;line<VT;line=line+1) begin
            if(line==VS) vsync_n=1;
            hsync_n=0; repeat(HS) tick();
            hsync_n=1;
            for(col=HS;col<HT;col=col+1) tick();
        end
        repeat(32) tick();

        if(!complete_seen || start_seen!=1 || done_seen!=1) begin
            $display("FAIL: frame markers start=%0d done=%0d complete=%b",
                     start_seen,done_seen,complete_seen);
            $fatal(1);
        end
        if(writes != EXPECTED_PIXELS) errors=errors+1;
        if(frame_pixel_count != EXPECTED_PIXELS) errors=errors+1;
        if(overflow || frame_start_rejected || fifo_level!=0) errors=errors+1;
        if(errors!=0) begin
            $display("FAIL: errors=%0d writes=%0d expected=%0d count=%0d fifo=%0d",
                     errors,writes,EXPECTED_PIXELS,frame_pixel_count,fifo_level);
            $fatal(1);
        end
        $display("PASS: standard 640x480 active frame, %0d RGB pixels",writes);
        $finish;
    end

    initial begin
        #100000000;
        $display("FAIL: standard VGA simulation timeout");
        $fatal(1);
    end
endmodule
