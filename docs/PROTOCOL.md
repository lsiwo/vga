# VGA Capture binary protocol v1

Все многобайтные числа передаются little-endian. UART: 8 data bits, no parity, 1 stop bit (8N1), default 2 000 000 бод. Между пакетами допускаются произвольные задержки. Приёмник обязан поддерживать частичные чтения, склейку пакетов и повторную синхронизацию по magic.

## Общий заголовок — 26 байт

| Offset | Размер | Поле | Описание |
|---:|---:|---|---|
| 0 | 2 | magic | AA 55 |
| 2 | 1 | version | 1 |
| 3 | 1 | packet_type | 1=FRAME, 2=TELEMETRY, 3=SAMPLE_BLOCK, 4=ERROR |
| 4 | 2 | header_length | 26 |
| 6 | 4 | payload_length | Размер payload в байтах |
| 10 | 4 | sequence | Счётчик пакетов, modulo 2^32 |
| 14 | 2 | width | Ширина кадра или количество пар sample для диагностических пакетов |
| 16 | 2 | height | Высота кадра; 1 для sample block |
| 18 | 2 | samples_per_line | Число samples на строку; для кадров обычно равно width |
| 20 | 1 | pixel_format | 0=NONE, 1=GRAY8, 2=RGB24 |
| 21 | 1 | flags | Зарезервировано, в v1 равно 0 |
| 22 | 4 | payload_crc32 | CRC-32/ISO-HDLC только от payload |

Максимальный payload в host decoder по умолчанию — 1 MiB. Приёмник отбрасывает заголовки с неверной версией/длиной и payload с неверной CRC.

## Тип 1 — FRAME

- pixel_format=1: GRAY8, payload = width × height байт.
- pixel_format=2: RGB24, interleaved RGB, payload = width × height × 3 байт.
- samples_per_line должен описывать количество samples в строке. В v1 host проверяет длину payload и использует width/height.

## Тип 2 — TELEMETRY (40 байт)

Структура: little-endian 6×u32, 6×u16, 1×u32.

| Поле | Тип | Значение |
|---|---|---|
| uptime_ms | u32 | Время работы firmware, мс |
| hsync_count | u32 | Суммарное число активных фронтов HSYNC |
| vsync_count | u32 | Суммарное число активных фронтов VSYNC |
| hsync_period_us | u32 | Скользящее среднее периода HSYNC, мкс |
| vsync_period_us | u32 | Скользящее среднее периода VSYNC, мкс |
| sample_rate_hz | u32 | Настроенная общая частота ADC conversions/с |
| red_min, red_max | u16, u16 | Min/max raw ADC за интервал |
| green_min, green_max | u16, u16 | Min/max raw ADC за интервал |
| blue_min, blue_max | u16, u16 | Min/max raw ADC за интервал |
| interval_sample_count | u32 | Число обработанных ADC conversions за интервал |

Значение 0xFFFF в min означает, что за интервал не было валидных выборок канала.

## Тип 3 — SAMPLE_BLOCK

Префикс 8 байт: sample_rate_hz u32, sample_count u16, channel_count u8, reserved u8.

После префикса идут sample_count пар по 2 байта: channel_id u8, value u8. Каналы: 0=R, 1=G, 2=B; value — старшие 8 бит 12-битного ADC результата.

## Тип 4 — ERROR

Payload: error_code u16. Код 0x0001 — ошибка конфигурации sync GPIO; 0x0002 — ADC DMA pool overflow/invalid state, после которого firmware пытается перезапустить ADC. Другие коды — усечённый esp_err_t.

## Совместимость

При изменении заголовка, packet type, формата sample block или кадрового payload синхронно обновляйте firmware, host/vga_capture/protocol.py, тесты и этот документ. Не меняйте samples_per_line только на одной стороне.
