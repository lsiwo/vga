# VGA Capture Host

Python 3.10+ desktop application for Windows/Linux. VGA Capture Studio provides serial-port selection, live telemetry, frame preview, PNG/RAW saving, CSV sample logging and a synthetic demo mode.

## Windows install and launch

From repository root, open PowerShell:

    powershell -ExecutionPolicy Bypass -File scripts/windows-setup.ps1
    scripts\windows-run.bat

Or run directly:

    host\.venv\Scripts\python.exe host\app.py

## Demo mode

Click **Запустить демонстрацию**. It creates a synthetic 160×120 RGB image. Click «Сохранить кадр» to save it to the selected captures folder. This checks the GUI and image writer only; no VGA source is connected.

## Connect ESP32-S3 diagnostic firmware

1. Connect the ESP32-S3 board over USB.
2. Select its COM port and baud rate (default 2,000,000).
3. Click **Подключить устройство**.
4. The app displays HSYNC/VSYNC and ADC telemetry and saves sample blocks to samples.csv.

The current ESP32-S3 firmware sends low-rate RGB monitor samples and sync telemetry, not actual VGA frames. The frame preview becomes a live hardware view only after the external ADC/FPGA capture path and frame transport are implemented and tested.

## Command-line viewer

For headless use or automation:

    host\.venv\Scripts\python.exe host\viewer.py --simulate --no-window --out captures
    host\.venv\Scripts\python.exe host\viewer.py --port COM5 --baud 2000000 --out captures --no-window

## Output files

- frame_*.png — decoded frame preview.
- frame_*.raw — original frame payload when RAW saving is enabled.
- samples.csv — low-rate ADC diagnostic samples.

A synthetic demo frame is never labelled as a physical VGA capture.

## Синтетическая проверка VGA v1

Из каталога host запустите `python transport_check.py`. Генератор прогоняет RGB24
640×480 через настоящие кодер и декодер; один кадр пропускается, один повреждается,
следующие должны быть приняты без сдвига последовательности. Для чистого прогона
используйте `--clean`. Показатели скорости относятся только к обработке в памяти:
это не тест UART, USB, Ethernet, платы или оконного приложения.
