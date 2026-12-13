# Roadmap and release gates

## v0.1.0-alpha — diagnostic prototype (published)
- [x] ESP32-S3 low-rate RGB monitoring and HSYNC/VSYNC counters.
- [x] UART protocol with sequence number and CRC32.
- [x] Python receiver, sample CSV, PNG/RAW frame receiver.
- [x] Host tests and ESP32-S3 CI build.

## v0.2 — host and RTL foundation
- [x] Windows setup/simulation scripts.
- [x] Parameterized FPGA active-video crop core.
- [x] Reduced-timing RTL testbench.
- [x] CI job for Icarus Verilog simulation.
- [ ] ADC calibration to millivolts and host waveform plots.
- [ ] Board-level FPGA top module, timing constraints and pin map.

## v0.3 — hardware design freeze
- [x] Shortlist Sipeed Tang Primer 20K Dock as FPGA platform candidate (revision/pinout freeze still required).
- [x] Shortlist 3 × AD9280 8-bit/32-MSPS ADCs as RGB channel candidates (analog and timing validation still required).
- [ ] Design wideband RGB front-end, clamp/bias, clocking and sync conditioning against component datasheets.
- [ ] Define a high-throughput host link and frame format; UART remains telemetry-only.
- [ ] Produce schematic, PCB files, orderable BOM and assembly notes.
- [ ] Run timing analysis and verify ADC-to-FPGA setup/hold margin.

## v1.0 — full VGA capture
- [ ] FPGA captures 640x480@60 from a known test pattern.
- [ ] Frame buffer and reliable host transport.
- [ ] Windows viewer displays live frames and sync/clock diagnostics.
- [ ] Long-duration capture test, CRC/drop-frame metrics and documented recovery.
- [ ] Hardware tests with measured waveforms and a tested assembled board.

## Release gate

A successful CI build is not proof of working hardware. v1.0 requires a real capture of a known VGA pattern, verified pixel geometry/colour, stable sync, measured electrical margins and sustained frame transport. No hardware is called tested until it has physically been built and measured.
