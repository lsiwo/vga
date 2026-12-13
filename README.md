# VGA Capture

Проект для приёма и исследования аналогового VGA-сигнала. Репозиторий содержит диагностическую прошивку ESP32-S3, Python-приложение для Windows/Linux, бинарный протокол, FPGA active-video crop core и документацию.

**Текущий статус:** программно проверенная alpha. Полноценный live VGA frame capture пока не заявляется: для него ещё требуется выбрать и собрать конкретную плату с тремя одновременными ADC, FPGA, frame buffer и быстрым host-интерфейсом.

## Уже реализовано
- ESP32-S3 диагностирует HSYNC/VSYNC и низкочастотные уровни RGB.
- UART-протокол с sequence number и CRC32.
- Python viewer принимает телеметрию, sample blocks и FRAME-пакеты, сохраняет PNG/RAW.
- Синтетический кадр генерируется без платы.
- FPGA RTL crop core и тестовый стенд для проверки активного окна.
- CI: Python tests, firmware build, RTL simulation.

## Структура
- firmware/ — ESP-IDF firmware for ESP32-S3.
- host/ — Python viewer and protocol library.
- fpga/ — active-video capture RTL and testbench.
- hardware/ — VGA diagnostic input, safety notes and full-capture reference architecture.
- docs/ — protocol, theory, calibration and release gates.
- scripts/ — Windows setup and simulation helpers.

## Windows quick start

Требуется Python 3.10+.

    powershell -ExecutionPolicy Bypass -File scripts/windows-setup.ps1
    scripts\windows-simulate.bat

Симуляция создаёт искусственный PNG-кадр. Она проверяет только host-программу, а не физический VGA-вход.

## ESP32-S3 diagnostic board

    host\.venv\Scripts\python.exe host\viewer.py --port COM5 --baud 2000000 --out captures

Замените COM5 на свой порт. Прошивка ESP32-S3 пока отправляет sync telemetry и low-rate RGB samples, а не полноценные кадры.

## Firmware build

    cd firmware
    pio run
    pio run -t upload
    pio device monitor -b 2000000

Плата по умолчанию — esp32-s3-devkitc-1. Перед подключением сверяйте GPIO и ревизию платы.

## FPGA simulation

    cd fpga
    iverilog -g2012 -o tb_capture tb/tb_vga_capture_core.v rtl/vga_capture_core.v
    vvp tb_capture

## Safety
- Только собственный VGA-источник и собственная аппаратура.
- Никогда не подключать VGA RGB/HSYNC/VSYNC напрямую к GPIO или ADC.
- VGA pin 9 (+5 V DDC) не использовать для питания платы.
- hardware/SCHEMATIC.md описывает диагностический low-bandwidth monitor path, не законченный full-speed RGB capture input.
- Полноценный аналоговый вход должен проектироваться под конкретные ADC datasheets, диапазон, termination, clamp, bias и clocking.

Полный релиз требует реального VGA test pattern capture, проверенной схемы и физического тестирования. См. docs/ROADMAP.md.

Лицензия пока не назначена.
