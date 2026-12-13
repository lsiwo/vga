#pragma once

/* Все настройки платы собраны здесь: сверяйте GPIO с конкретной ревизией платы. */
#define VGA_UART_BAUD_RATE              2000000
#define VGA_UART_TX_GPIO                43
#define VGA_UART_RX_GPIO                44

/* На ESP32-S3 GPIO1/2/3 соответствуют ADC1_CH0/CH1/CH2. */
#define VGA_ADC_GPIO_R                  1
#define VGA_ADC_GPIO_G                  2
#define VGA_ADC_GPIO_B                  3
#define VGA_ADC_SAMPLE_RATE_HZ          80000U
#define VGA_ADC_ATTENUATION_DB          12
#define VGA_ADC_DMA_FRAME_BYTES         256U
#define VGA_ADC_DMA_POOL_BYTES          8192U
#define VGA_ADC_READ_TIMEOUT_MS         10U

/* Компараторы должны выдавать активный LOW импульс синхронизации. */
#define VGA_HSYNC_GPIO                  12
#define VGA_VSYNC_GPIO                  13

#define VGA_SAMPLE_DECIMATION           16U
#define VGA_SAMPLE_BLOCK_PAIRS          64U
#define VGA_TELEMETRY_INTERVAL_MS       500U
#define VGA_PROTOCOL_VERSION            1U
#define VGA_PROTOCOL_MAX_PAYLOAD        256U

/* Для ESP32-S3 ESP-IDF 5.2 high threshold ADC continuous = 83333 samples/s. */
#define VGA_ADC_SAMPLE_RATE_LIMIT_HZ    83333U
