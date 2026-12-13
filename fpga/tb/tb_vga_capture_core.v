`timescale 1ns/1ps
module tb_vga_capture_core;
    localparam integer HS=4, HB=2, HA=8, HT=16;
    localparam integer VS=1, VB=1, VA=4, VT=8;
    reg clk=0, reset_n=0, hsync_n=1, vsync_n=1;
    reg [7:0] red=8'h11, green=8'h22, blue=8'h33;
    wire pixel_valid;
    wire [9:0] pixel_x, pixel_y;
    wire [7:0] pixel_red, pixel_green, pixel_blue;
    wire frame_start, frame_done;
    wire [31:0] captured_pixels;
    integer seen=0, errors=0, line, col, start_count=0, done_count=0;
    integer expected_x, expected_y;

    always #5 clk=~clk;
    vga_capture_core #(
        .H_SYNC(HS),.H_BACK_PORCH(HB),.H_ACTIVE(HA),
        .V_SYNC(VS),.V_BACK_PORCH(VB),.V_ACTIVE(VA),.H_TOTAL(HT)
    ) dut (
        .pixel_clk(clk),.reset_n(reset_n),.hsync_n(hsync_n),.vsync_n(vsync_n),
        .red(red),.green(green),.blue(blue),.pixel_valid(pixel_valid),
        .pixel_x(pixel_x),.pixel_y(pixel_y),.pixel_red(pixel_red),
        .pixel_green(pixel_green),.pixel_blue(pixel_blue),
        .frame_start(frame_start),.frame_done(frame_done),
        .captured_pixels(captured_pixels)
    );

    task tick;
        begin
            @(posedge clk); #1;
            if(frame_start) start_count=start_count+1;
            if(frame_done) done_count=done_count+1;
            if(pixel_valid) begin
                expected_x=seen % HA;
                expected_y=seen / HA;
                if(pixel_x !== expected_x || pixel_y !== expected_y) begin
                    $display("FAIL coordinate: pixel %0d got (%0d,%0d), expected (%0d,%0d)",
                             seen,pixel_x,pixel_y,expected_x,expected_y);
                    errors=errors+1;
                end
                if(pixel_x>=HA || pixel_y>=VA) errors=errors+1;
                if(pixel_red!==8'h11 || pixel_green!==8'h22 || pixel_blue!==8'h33) errors=errors+1;
                seen=seen+1;
            end
        end
    endtask

    initial begin
        repeat(4) tick();
        reset_n=1;
        vsync_n=0; repeat(2) tick();
        vsync_n=1; repeat(2) tick();
        for(line=0;line<VT;line=line+1) begin
            hsync_n=0; repeat(HS) tick();
            hsync_n=1;
            for(col=HS;col<HT;col=col+1) tick();
        end
        repeat(4) tick();

        if(seen!=HA*VA) begin
            $display("FAIL expected %0d pixels got %0d",HA*VA,seen);
            $fatal(1);
        end
        if(captured_pixels!=HA*VA) errors=errors+1;
        if(start_count!=1 || done_count!=1) errors=errors+1;
        if(errors!=0) begin
            $display("FAIL %0d errors; starts=%0d done=%0d captured=%0d",
                     errors,start_count,done_count,captured_pixels);
            $fatal(1);
        end
        $display("PASS %0d active pixels with ordered coordinates and RGB",seen);
        $finish;
    end
endmodule
