`timescale 1ns/1ps
module tb_vga_uart_top;
    reg clk=0, reset_n=0, hs=1, vs=1;
    reg [7:0] r=0, g=0, b=0;
    wire tx;
    integer received=0, out, bit_no;
    reg [7:0] byte_rx;
    localparam integer BYTE_COUNT=26+80*60*3;
    localparam realtime BIT=125.875; // номинальные 2 Мбод при масштабе такта теста
    reg [1023:0] output_path;
    always #5 clk=~clk;
    vga_uart_top dut(clk, reset_n, hs, vs, r, g, b, tx);

    // Считываем именно UART 8N1, не внутреннюю очередь передатчика.
    always @(negedge tx) begin
        #(BIT/2);
        if (tx !== 1'b0) $fatal(1, "Bad start bit");
        for (bit_no=0;bit_no<8;bit_no=bit_no+1) begin
            #BIT; byte_rx[bit_no]=tx;
        end
        #BIT;
        if (tx !== 1'b1) $fatal(1, "Bad stop bit");
        $fwrite(out,"%c",byte_rx);
        received=received+1;
    end

    task drive_frame(input integer rows, input [7:0] rr, gg, bb);
        integer row, col;
        begin
            vs=0;
            repeat (4) @(negedge clk);
            for(row=0; row<rows; row=row+1) begin
                if(row==2) vs=1;
                for(col=0; col<800; col=col+1) begin
                    hs=col>=96;
                    r=rr; g=gg; b=bb;
                    @(negedge clk);
                end
            end
            hs=1; vs=1;
            repeat(800) @(negedge clk);
        end
    endtask

    initial begin
        if (!$value$plusargs("out=%s",output_path)) $fatal(1,"Missing +out");
        out=$fopen(output_path,"wb");
        if(out==0) $fatal(1,"Cannot open UART output");
        repeat(4) @(negedge clk);
        reset_n=1;
        drive_frame(90,8'hff,8'hff,8'hff); // ранний VSYNC: не должно быть пакета
        drive_frame(525,8'h12,8'h34,8'h56);
        wait(received>=BYTE_COUNT);
        repeat(30) @(negedge clk);
        if(received!=BYTE_COUNT) $fatal(1,"Unexpected bytes after frame 1");
        drive_frame(525,8'h89,8'hab,8'hcd);
        wait(received>=2*BYTE_COUNT);
        repeat(40000) @(negedge clk);
        if(received!=2*BYTE_COUNT) $fatal(1,"Unexpected bytes after frame 2");
        $fclose(out);
        $display("PASS: UART 8N1, %0d bytes, two frames after truncated frame",received);
        $finish;
    end
    initial begin
        #90000000;
        $fatal(1,"UART simulation timeout: %0d bytes",received);
    end
endmodule
