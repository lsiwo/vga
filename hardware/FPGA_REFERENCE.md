# Full-capture hardware reference architecture

This document selects a practical engineering target for the next hardware revision. It is a design proposal, not a released PCB or a verified wiring harness.

## FPGA platform candidate: Sipeed Tang Primer 20K Dock

The official Sipeed documentation lists the Primer 20K core with a GW2A-LV18 FPGA, 20,736 LUT4 logic cells, 128 Mbit DDR3, and 117 available IO. The Dock expansion is documented with USB 2.0 and Ethernet. These resources are a better fit for a 24-bit RGB capture pipeline and frame buffering than the smaller Tang Nano boards.

References:
- https://wiki.sipeed.com/hardware/en/tang/tang-primer-20k/primer-20k.html
- https://wiki.sipeed.com/hardware/en/tang/

Before pin assignment, freeze the exact core-board and Dock revision and download the matching schematic, pin map, IO bank voltages, DDR3 timing constraints and reference project. Do not copy pin numbers from a different revision.

## ADC candidate: 3 × Analog Devices AD9280

One ADC per colour channel:
- 8-bit, 32 MSPS converter; VGA 640x480@60 pixel clock is 25.175 MHz.
- Common sample clock to all three ADCs.
- Straight-binary digital output.
- The ADC supports adjustable input range/offset and includes a clamp function; analog front-end values must be designed from the current datasheet and measured VGA levels.

Official datasheet/product page:
- https://www.analog.com/en/products/ad9280.html
- https://www.analog.com/media/en/technical-documentation/data-sheets/AD9280.pdf

32 MSPS is a maximum conversion capability, not a guarantee of correct image sampling. The actual ADC clock must be phase-aligned to the VGA pixel clock. The design must budget ADC clock-to-output delay, FPGA setup/hold, input skew between the three ADCs, clock jitter and analog bandwidth. A PLL/phase adjustment or external clock-recovery method is required.

## Signal path

    VGA DE-15
       |-- R -> 75-ohm termination -> protected/bias RGB front end -> AD9280 R
       |-- G -> 75-ohm termination -> protected/bias RGB front end -> AD9280 G
       |-- B -> 75-ohm termination -> protected/bias RGB front end -> AD9280 B
       |-- HSYNC/VSYNC -> protected comparators / FPGA sync inputs
       `-- GND -> controlled analog/digital ground strategy

    3 × AD9280 (shared pixel clock)
       |-- 24-bit RGB data bus
       `-- clock/status
              |
              v
       Tang Primer 20K Dock FPGA
       |-- sync alignment and active-video crop
       |-- frame buffer in DDR3
       |-- frame sequence + CRC
       `-- host transport (USB 2.0 or Ethernet)
              |
              v
       Windows/Linux VGA Capture Viewer

The low-pass ESP32-S3 diagnostic input documented in SCHEMATIC.md is a separate monitor path. Do not reuse it for full-resolution RGB capture.

## Memory and bandwidth

One 640x480 RGB24 frame is 921,600 bytes. A single frame fits comfortably in the board's documented 128-Mbit DDR3 capacity, but a production implementation should use ping-pong buffers and account for DDR3 refresh/arbitration. Continuous 60 Hz RGB24 transport is approximately 55.3 MB/s before protocol overhead; choose and benchmark the host link rather than assuming a UART bridge can carry it.

## Engineering gates before PCB order
1. Confirm exact board revision, IO bank voltage and pin map.
2. Confirm AD9280 package, availability, datasheet revision and recommended input network.
3. Design a three-channel analog front end with 75-ohm source termination, clamp/bias, anti-alias characteristics and test points.
4. Calculate clock phase and ADC data timing margins using datasheet min/max values.
5. Produce board-specific Gowin constraints and DDR3 configuration.
6. Simulate capture, memory writes, frame packetizer and host transport.
7. Bench-test with a known VGA pattern and oscilloscope before connecting any computer/video source.

No exact ADC-to-FPGA pin map or fabrication files are included yet because these depend on the exact board revision and selected ADC package. This is intentional: guessing those values could damage the FPGA or ADCs.
