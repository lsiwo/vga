# Roadmap and release gates

## v0.1.0-alpha — diagnostic prototype (published)
- [x] ESP32-S3 low-rate RGB monitoring and HSYNC/VSYNC counters.
- [x] UART protocol with sequence number and CRC32.
- [x] Python receiver, sample CSV, PNG/RAW frame receiver.
- [x] Host tests and ESP32-S3 CI build.

## v0.2 — host and RTL foundation
- [x] Windows setup and launch scripts.
- [x] VGA Capture Studio GUI: serial-port selection, telemetry, frame preview, PNG/RAW and CSV output.
- [x] Python CLI for headless use.
- [x] Parameterized FPGA active-video crop core and sync/RGB alignment.
- [x] FIFO-backed generic frame writer with memory-controller handshake.
- [x] Integrated crop-to-FIFO pipeline wrapper.
- [x] Self-checking RTL tests for crop, FIFO ordering, frame reset, overflow and pipeline integration.
- [x] CI for Python tests, Windows GUI packaging, ESP32-S3 firmware and RTL simulation.

## v0.3 — hardware design freeze
- [x] Shortlist Sipeed Tang Primer 20K Dock as FPGA platform candidate (revision/pinout freeze still required).
- [x] Shortlist 3 × AD9280 8-bit/32-MSPS ADCs as RGB channel candidates (analog and timing validation still required).
- [ ] Select exact core-board/Dock revision and validate all IO bank voltages.
- [ ] Design wideband RGB front-end, clamp/bias, clocking and sync conditioning against component datasheets.
- [ ] Implement DDR3 controller integration and ping-pong frame ownership.
- [ ] Implement host transport (USB device core or Ethernet MAC) and benchmark sustained throughput.
- [ ] Produce schematic, PCB files, orderable BOM and assembly notes.
- [ ] Run timing analysis and verify ADC-to-FPGA setup/hold margin.

## v1.0 — full VGA capture
- [ ] FPGA captures 640x480 from a known test pattern.
- [ ] Stable frame buffering with no FIFO overflow.
- [ ] Reliable frame transport to Windows/Linux viewer.
- [ ] Sustained capture test, CRC/drop-frame metrics and documented recovery.
- [ ] Hardware tests with measured waveforms and a tested assembled board.

## Release gate

A successful CI build is not proof of working hardware. v1.0 requires a real capture of a known VGA pattern, verified pixel geometry/colour, stable sync, measured electrical margins and sustained frame transport. No hardware is called tested until it has physically been built and measured.
