# VGA Capture Host

Python 3.10+ application for reading serial packets, previewing frames and saving data.

## Windows install

Run PowerShell from repository root:

    powershell -ExecutionPolicy Bypass -File scripts/windows-setup.ps1

## Simulation without hardware

    scripts\windows-simulate.bat

This creates a synthetic 160x120 RGB frame and verifies the host decoder/image writer only. It is not a hardware capture.

## ESP32-S3 diagnostic firmware

    host\.venv\Scripts\python.exe host\viewer.py --port COM5 --baud 2000000 --out captures

Replace COM5 with the actual USB-UART port. Use --no-window to disable preview, --no-raw to skip raw frame output, and --max-frames 10 to stop after ten received frames.

Current ESP32-S3 firmware sends low-rate RGB monitor samples and sync telemetry, not actual frame packets. The viewer already supports FRAME packets from the future FPGA transport.
