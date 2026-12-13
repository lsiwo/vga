# VGA input — diagnostic reference, not a fabrication-ready schematic

**Use only with your own VGA source and test equipment.** This is not an isolated measurement instrument.

## DE-15 connector

| Pin | Signal | Use |
|---:|---|---|
| 1 | Red | 75-ohm terminated RGB monitor input |
| 2 | Green | 75-ohm terminated RGB monitor input |
| 3 | Blue | 75-ohm terminated RGB monitor input |
| 6, 7, 8 | RGB returns | Analog ground, controlled star point |
| 13 | HSYNC | Divider/protection then LM311 comparator to ESP32-S3 GPIO12 |
| 14 | VSYNC | Divider/protection then LM311 comparator to ESP32-S3 GPIO13 |
| 9 | +5 V DDC | Do not connect |
| 12, 15 | DDC | Not used |

## Low-bandwidth RGB monitor path (repeat R/G/B)

    VGA R/G/B ──┬── RTERM 75 Ω, 1% ── AGND
                |
                └── RIN 1 kΩ ──●──── Ux OPA356 (+IN)
                               ├── CIN 22 nF ── AGND
                               ├── DLOW 1N4148 clamp to AGND
                               └── BAT54S clamp to AGND/+3V3

    Ux OPA356:
      (-IN) ── RG 10 kΩ ── AGND
      OUT  ── RF 30.1 kΩ ── (-IN)
      OUT  ── ROUT 100 Ω ── ESP32-S3 ADC1 GPIO
      V+ ── +3V3; V- ── AGND; 100 nF local bypass

- Nominal VGA RGB is approximately 0…0.7 V into 75 Ω; RTERM terminates the source.
- Non-inverting gain is approximately 4.01; nominal output about 0…2.8 V.
- RIN/CIN form a low-pass near 6.7 kHz. This deliberately averages video for the ESP32-S3 low-rate ADC and destroys pixel-level information. It is not the full-resolution capture path.
- Verify OPA356 input common-mode, output swing, supply limits, stability and protection against its current datasheet and exact PCB layout before assembly. This text is not a PCB fabrication package.
- DLOW/BAT54S are secondary transient clamps only. A complete protection network must be validated against source fault levels and ADC absolute maximum ratings.

## Sync monitor path (repeat for HSYNC/VSYNC)

    VGA HSYNC/VSYNC ── R1 10 kΩ ──●── R3 1 kΩ ── LM311 (+IN)
                                  ├── R2 20 kΩ ── GND
                                  ├── DLOW clamp to GND
                                  └── BAT54S clamp to GND/+3V3

    LM311, 5 V supply:
      (+IN) ← divided sync
      (-IN) ← VREF 1.65 V from 10k/10k divider, 100 nF to GND
      Emitter → GND
      Collector → GPIO, 4.7 kΩ pull-up to +3V3

For nominal 0…5 V TTL sync, 10k/20k gives approximately 0…3.33 V at the comparator input. Verify the comparator polarity and actual output at the GPIO; firmware counts falling edges. LM311 gets regulated +5 V from the board supply, never VGA pin 9. Use 100 nF local bypass.

## Full-resolution capture architecture (not yet a complete board design)

A separate path is required: three simultaneous 8-bit ADC channels, wideband analog front ends, common low-jitter pixel clock, FPGA with suitable IO banks, at least one frame buffer, and a high-throughput host link. One RGB24 640x480 frame is 921,600 bytes; UART at 2 Mbaud is telemetry-only.

The FPGA RTL in fpga/rtl is only an active-window crop core. ADC selection, PLL, memory controller, USB/PCIe transport, pin constraints and PCB layout remain board-specific engineering tasks. Do not fabricate from this document alone.

## First power-on checks

1. VGA disconnected: check shorts between rails and ground.
2. Power board and verify all rails.
3. Confirm VGA pin 9 is not connected to board power.
4. Use a known generator and oscilloscope to verify RGB monitor outputs stay within the ESP32-S3 ADC range.
5. Verify sync comparator output is 0…3.3 V before GPIO connection.
6. Only then connect your own VGA source.

Never connect VGA RGB/sync directly to MCU or FPGA GPIO/ADC pins.
