# VGA Capture

Проект для приёма и исследования аналогового VGA-сигнала. Репозиторий содержит диагностическую прошивку ESP32-S3, Windows GUI, Python CLI, бинарный протокол, FPGA crop core, FIFO-backed frame writer и документацию.

**Текущий статус:** программно проверенная alpha. Полноценный live VGA frame capture пока не заявляется: для него ещё требуется выбрать и собрать конкретную плату с тремя одновременными ADC, FPGA, DDR3 frame buffers и быстрым host-интерфейсом.

## Быстрый USB-прототип

Для живой картинки без собственной платы есть [отдельный прототип](prototype/README.md): активный VGA→HDMI-конвертер, USB-захват UVC и локальная страница для предпросмотра и PNG. Это не проверка проекта FPGA.

## Цифровой прототип через UART

Для захвата с собственной платы добавлен [тракт FPGA → UART → Python](docs/UART-PREVIEW.md). Он делает уменьшенные кадры 80×60 RGB, не меняя протокол. Это цифровая симуляция; аналоговый вход и физическая плата не проверены.

## Уже реализовано
- ESP32-S3 диагностирует HSYNC/VSYNC и низкочастотные уровни RGB.
- UART-протокол с sequence number и CRC32.
- Windows GUI: COM-порт, телеметрия, предпросмотр кадров, PNG/RAW, CSV samples и демо.
- Python CLI для headless-запуска и диагностики.
- FPGA RTL crop core с синхронизацией HSYNC/VSYNC и RGB.
- FIFO-backed frame writer с write-ready/write-valid интерфейсом.
- Интегрированный crop-to-FIFO pipeline wrapper.
- CI: Python tests, Windows GUI executable, firmware build, RTL simulation.

## Структура
- firmware/ — ESP-IDF firmware for ESP32-S3.
- host/ — Windows GUI, Python CLI and protocol library.
- fpga/ — crop core, frame writer, pipeline wrapper and testbenches.
- hardware/ — VGA diagnostic input, safety notes and full-capture reference architecture.
- docs/ — protocol, theory, calibration and release gates.
- scripts/ — Windows setup and launch helpers.

## Windows quick start
Для Windows x64 без Python используйте [Portable ZIP](https://github.com/lsiwo/vga/releases/tag/v0.4.0-alpha.1): подробности в [инструкции](docs/WINDOWS-PORTABLE.md). Ниже приведён запуск из исходников.


Требуется Python 3.10+.

    powershell -ExecutionPolicy Bypass -File scripts/windows-setup.ps1
    scripts\windows-run.bat

Для демонстрации интерфейса нажми «Запустить демонстрацию». Это синтетическое изображение, не реальный сигнал VGA.

## ESP32-S3 diagnostic board

Подключи плату по USB, выбери COM-порт в приложении VGA Capture Studio и нажми «Подключить устройство». Текущая прошивка передаёт sync telemetry и low-rate RGB samples, а не полноценные видеокадры.

CLI режим:

    host\.venv\Scripts\python.exe host\viewer.py --port COM5 --baud 2000000 --out captures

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

Полный набор RTL-тестов и аппаратные ограничения описаны в fpga/README.md.

## Safety
- Только собственный VGA-источник и собственная аппаратура.
- Никогда не подключать VGA RGB/HSYNC/VSYNC напрямую к GPIO или ADC.
- VGA pin 9 (+5 V DDC) не использовать для питания платы.
- hardware/SCHEMATIC.md описывает диагностический low-bandwidth monitor path, не законченный full-speed RGB capture input.
- Полноценный аналоговый вход должен проектироваться под конкретные ADC datasheets, диапазон, termination, clamp, bias и clocking.

Полный релиз требует реального VGA test pattern capture, проверенной схемы и физического тестирования. См. docs/ROADMAP.md.

Лицензия пока не назначена.
