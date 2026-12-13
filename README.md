# VGA Capture

Учебный проект для безопасного исследования собственного VGA-источника: мониторинг HSYNC/VSYNC, низкоскоростное измерение RGB, UART и Python viewer.

Статус: 0.1.0-alpha. ESP32-S3 сейчас работает как диагностический монитор. Встроенный ADC не обеспечивает полноценный захват 640x480@60; кадровые пакеты поддерживаются host-программой для будущего внешнего ADC/FPGA этапа.

## Структура
- firmware/ — ESP-IDF firmware для ESP32-S3.
- host/ — Python viewer, протокол и тесты.
- hardware/ — безопасный входной каскад и BOM.
- docs/ — теория VGA, протокол, калибровка и roadmap.

## Быстрый старт host
Требуется Python 3.10+.

    cd host
    python -m venv .venv
    python -m pip install -r requirements.txt -r requirements-dev.txt
    python viewer.py --simulate --no-window --out ../captures
    python -m pytest -q

Для платы: python viewer.py --port COM5 --baud 2000000 --out ../captures. На Linux укажите /dev/ttyUSB0 вместо COM5.

## Сборка firmware
Установите PlatformIO Core и ESP-IDF toolchain:

    cd firmware
    pio run
    pio run -t upload
    pio device monitor -b 2000000

Плата по умолчанию — esp32-s3-devkitc-1. Сверьте UART0 GPIO43/44 и ADC GPIO1/2/3 с pinout вашей платы.

## Безопасность
- Подключать только собственный VGA-источник.
- Никогда не подключать VGA RGB/HSYNC/VSYNC напрямую к GPIO/ADC: обязателен входной каскад hardware/SCHEMATIC.md.
- VGA pin 9 (+5 V DDC) не подключать к плате; DDC 12/15 не используются.
- Проверить напряжения мультиметром/осциллографом до подключения источника.

## Ограничения
ESP-IDF 5.2 для ESP32-S3 задаёт верхний предел ADC continuous около 83 333 преобразований/с. Текущая прошивка настроена на 80 000 преобразований/с суммарно по трём каналам. Это мониторинг уровней и синхронизации, не пиксельный захват. Для 640x480@60 нужен внешний быстрый ADC и FPGA/аппаратная логика синхронизации и буферизации.

## Документы
- hardware/SCHEMATIC.md
- hardware/BOM.md
- docs/PROTOCOL.md
- docs/THEORY.md
- docs/CALIBRATION.md
- docs/ROADMAP.md

Лицензия пока не назначена; права на повторное использование отдельно не предоставлены.
