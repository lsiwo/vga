`timescale 1ns/1ps
module tb_vga_capture_recovery;
    localparam HS=4, HB=2, HA=8, HT=16, VS=1, VB=1, VA=4;
    reg clk=0, reset_n=0, hsync_n=1, vsync_n=1, write_ready=0;
    wire write_valid, frame_complete, frame_ok, overflow, rejected;
    wire [31:0] write_addr, write_data, pixels;
    integer completed=0, accepted=0, writes=0, absolute_writes=0;
    localparam [31:0] BASE=32'h2000;
    always #5 clk=~clk;

    vga_capture_pipeline #(
        .H_SYNC(HS),.H_BACK_PORCH(HB),.H_ACTIVE(HA),.V_SYNC(VS),
        .V_BACK_PORCH(VB),.V_ACTIVE(VA),.H_TOTAL(HT),
        .FIFO_ADDR_BITS(2),.FRAME_BASE_ADDR(BASE)
    ) dut (
        .pixel_clk(clk),.reset_n(reset_n),.hsync_n(hsync_n),.vsync_n(vsync_n),
        .red(8'h12),.green(8'h34),.blue(8'h56),
        .write_valid(write_valid),.write_ready(write_ready),
        .write_addr(write_addr),.write_data(write_data),
        .frame_complete(frame_complete),.frame_ok(frame_ok),
        .overflow(overflow),.frame_start_rejected(rejected),.frame_pixel_count(pixels)
    );

    always @(posedge clk) begin
        if (write_valid && write_ready) begin
            if (write_addr !== BASE + 4*writes || write_data !== 32'h00123456)
                $fatal(1,"bad write after recovery: addr=%h data=%h",write_addr,write_data);
            writes=writes+1;
            absolute_writes=absolute_writes+1;
        end
        if (frame_ok && !frame_complete)
            $fatal(1,"frame_ok must accompany completion");
        if (frame_complete) begin
            if (completed==0 && (writes != 4 || frame_ok))
                $fatal(1,"overflow must invalidate only the current frame");
            if (completed==1 && (writes != HA || frame_ok))
                $fatal(1,"truncated frame was published or counted incorrectly");
            if (completed==2 && (writes != HA*VA || !frame_ok))
                $fatal(1,"good frame was not recovered");
            completed=completed+1;
            if (frame_ok) accepted=accepted+1;
            writes=0;
        end
    end

    task sync_frame;
        begin
            vsync_n=0; repeat(4) @(negedge clk);
            vsync_n=1; repeat(4) @(negedge clk);
        end
    endtask
    task lines(input integer n);
        integer i;
        begin
            for (i=0;i<n;i=i+1) begin
                hsync_n=0; repeat(HS) @(negedge clk);
                hsync_n=1; repeat(HT-HS) @(negedge clk);
            end
        end
    endtask

    initial begin
        repeat(4) @(negedge clk); reset_n=1;
        sync_frame(); lines(2); sync_frame();
        if (completed!=0 || !overflow) $fatal(1,"must wait for write acceptance");
        write_ready=1;
        wait(completed==1); @(negedge clk);
        // Previous VSYNC aligned this frame; interrupt it after one active line.
        lines(2); sync_frame();
        wait(completed==2); @(negedge clk);
        lines(8); repeat(12) @(negedge clk);
        if (completed!=3 || accepted!=1 || absolute_writes!=44 || rejected || pixels!=32)
            $fatal(1,"wrong recovery counts: completed=%0d accepted=%0d writes=%0d",completed,accepted,absolute_writes);
        $display("PASS: overflow and truncated frames rejected, next good frame accepted");
        $finish;
    end
    initial begin #100000; $fatal(1,"recovery test timeout"); end
endmodule
