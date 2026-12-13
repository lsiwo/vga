# Full-capture hardware reference architecture

This is an engineering target, not a released PCB or a verified wiring harness. Board and component selection remains provisional until exact revisions, datasheets, pin maps and timing margins are frozen.

## FPGA candidate: Sipeed Tang Primer 20K Dock

Sipeed documents the core around the GW2A-LV18 FPGA (20,736 LUT4) with DDR3 memory. The Primer 20K datasheet specifies a 1-Gbit DDR3 device (128 MiB). The Dock exposes a user USB interface through a USB3317 PHY and Ethernet through an RTL8201F PHY. The wiki summary lists 117 available IO on the core board.

Official references:
- https://wiki.sipeed.com/hardware/en/tang/tang-primer-20k/primer-20k.html
- https://wiki.sipeed.com/hardware/en/tang/
- https://dl.sipeed.com/fileList/TANG/Primer_20K/01_Specification/Sipeed%20Tang%20Primer%2020K%20Datasheet%20V1.0.pdf

Important: the USB PHY and Ethernet PHY are not themselves a ready-made frame-streaming endpoint. The FPGA design still needs a compatible USB device/bridge core or Ethernet MAC, protocol, buffering and host driver. Ethernet PHY is 10/100 class and cannot carry uncompressed 640x480 RGB24 at 60 fps. USB 2.0 High-Speed theoretical line rate is 480 Mbit/s; 55.3 MB/s raw payload is too close to the theoretical ceiling to assume a robust sustained stream. Benchmark actual throughput before committing to this board as the final host transport.

Before pin assignment, freeze the exact core-board and Dock revision and download the matching schematic, pin map, IO bank voltages, DDR3 timing constraints and reference project. Do not copy pin numbers from another revision.

## ADC candidate: 3 × Analog Devices AD9280

One ADC per colour channel:
- 8-bit, 32 MSPS converter; VGA 640x480@60 pixel clock is 25.175 MHz.
- Common sample clock to all three ADCs.
- Straight-binary digital output.
- Adjustable input range/offset and an on-chip clamp function for DC restoration.
- ADI currently lists the AD9280 product as Production; confirm exact package availability and lifecycle before BOM freeze.

Official datasheet/product page:
- https://www.analog.com/en/products/ad9280.html
- https://www.analog.com/media/en/technical-documentation/data-sheets/AD9280.pdf

32 MSPS is a maximum conversion capability, not a guarantee of correct image sampling. The actual ADC clock must be phase-aligned to the VGA pixel clock. Budget ADC clock-to-output delay, FPGA setup/hold, inter-channel skew, clock jitter and analog bandwidth. A PLL/phase adjustment or external clock-recovery method is required. Validate timing using datasheet min/max values and an oscilloscope.

## Signal path

    VGA DE-15
       |-- R -> 75-ohm termination -> protected/bias RGB front end -> AD9280 R
       |-- G -> 75-ohm termination -> protected/bias RGB front end -> AD9280 G
       |-- B -> 75-ohm termination -> protected/bias RGB front end -> AD9280 B
       |-- HSYNC/VSYNC -> protected comparators / FPGA sync inputs
       `-- GND -> controlled analog/digital ground strategy

    3 × AD9280 (shared, phase-aligned pixel clock)
       |-- 24-bit RGB bus
       `-- clock/status
              |
              v
       Tang Primer 20K Dock FPGA
       |-- sync alignment and active-video crop
       |-- FIFO-backed memory write path
       |-- DDR3 ping-pong frame buffers (controller still required)
       |-- frame sequence + CRC
       `-- USB device / Ethernet MAC transport (not yet implemented)
              |
              v
       Windows/Linux VGA Capture Studio

The low-pass ESP32-S3 diagnostic input documented in SCHEMATIC.md is a separate monitor path. Do not reuse it for full-resolution RGB capture.

## Memory and bandwidth

One 640x480 RGB24 frame is 921,600 bytes; two frame buffers require about 1.76 MiB, comfortably below 128 MiB DDR3. The generic RTL frame writer stores one 0x00RRGGBB word per pixel and queues writes to a board-specific memory controller.

Continuous 60 Hz RGB24 transport is approximately 55.3 MB/s before protocol overhead. RGB565 at 60 Hz is about 36.9 MB/s. The Dock's 10/100 Ethernet PHY is suitable for diagnostics or reduced frame rate/resolution, not raw RGB24 60 Hz. USB 2.0 High-Speed theoretical bandwidth is 60 MB/s before protocol overhead, so it must be benchmarked and may require RGB565, lower frame rate, compression or a different transport. Do not promise 640x480 RGB24@60 until sustained payload throughput has been measured.

## Engineering gates before PCB order

1. Confirm exact core-board and Dock revision, IO bank voltage and pin map.
2. Confirm AD9280 package, availability, datasheet revision and recommended input network.
3. Design a three-channel analog front end with 75-ohm source termination, clamp/bias, anti-alias characteristics and test points.
4. Calculate clock phase and ADC-to-FPGA timing margins using datasheet min/max values.
5. Produce board-specific Gowin constraints and DDR3 controller configuration.
6. Implement and simulate frame-buffer arbitration, ping-pong ownership, frame packetizer and host transport.
7. Bench-test with a known VGA pattern and oscilloscope before connecting any computer/video source.

No exact ADC-to-FPGA pin map or fabrication files are included yet because these depend on the exact board revision and selected ADC package. This is intentional: guessing those values could damage the FPGA or ADCs.
