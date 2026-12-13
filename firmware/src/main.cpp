#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstring>

#include "driver/gpio.h"
#include "driver/uart.h"
#include "esp_adc/adc_continuous.h"
#include "esp_err.h"
#include "esp_intr_alloc.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "hal/adc_types.h"
#include "soc/soc_caps.h"

#include "vga_config.h"

#if VGA_ADC_SAMPLE_RATE_HZ > VGA_ADC_SAMPLE_RATE_LIMIT_HZ
#error "VGA_ADC_SAMPLE_RATE_HZ exceeds the ESP32-S3 ADC continuous-mode limit"
#endif

namespace {

constexpr uart_port_t kUartPort = UART_NUM_0;
constexpr uint8_t kMagic0 = 0xAA;
constexpr uint8_t kMagic1 = 0x55;
constexpr uint8_t kPacketTypeTelemetry = 0x02;
constexpr uint8_t kPacketTypeSampleBlock = 0x03;
constexpr uint8_t kPacketTypeError = 0x04;
constexpr uint16_t kHeaderSize = 26;
constexpr size_t kSamplePrefixSize = 8;
constexpr size_t kSamplePayloadCapacity =
    kSamplePrefixSize + VGA_SAMPLE_BLOCK_PAIRS * 2U;

portMUX_TYPE s_sync_mux = portMUX_INITIALIZER_UNLOCKED;
adc_continuous_handle_t s_adc_handle = nullptr;
adc_digi_pattern_config_t s_adc_pattern[3] = {};

volatile int64_t s_last_hsync_us = 0;
volatile int64_t s_last_vsync_us = 0;
volatile uint32_t s_hsync_period_us = 0;
volatile uint32_t s_vsync_period_us = 0;
volatile uint32_t s_hsync_count = 0;
volatile uint32_t s_vsync_count = 0;

uint32_t s_sequence = 0;
uint32_t s_interval_adc_samples = 0;
uint32_t s_decimation_counter = 0;
uint16_t s_min[3] = {0xFFFF, 0xFFFF, 0xFFFF};
uint16_t s_max[3] = {0, 0, 0};
uint8_t s_sample_payload[kSamplePayloadCapacity] = {};
uint16_t s_sample_pairs = 0;

void put_u16_le(uint8_t *dst, uint16_t value) {
    dst[0] = static_cast<uint8_t>(value & 0xFFU);
    dst[1] = static_cast<uint8_t>((value >> 8U) & 0xFFU);
}

void put_u32_le(uint8_t *dst, uint32_t value) {
    dst[0] = static_cast<uint8_t>(value & 0xFFU);
    dst[1] = static_cast<uint8_t>((value >> 8U) & 0xFFU);
    dst[2] = static_cast<uint8_t>((value >> 16U) & 0xFFU);
    dst[3] = static_cast<uint8_t>((value >> 24U) & 0xFFU);
}

uint32_t crc32_ieee(const uint8_t *data, size_t length) {
    uint32_t crc = 0xFFFFFFFFU;
    for (size_t i = 0; i < length; ++i) {
        crc ^= data[i];
        for (uint8_t bit = 0; bit < 8; ++bit) {
            const uint32_t mask = 0U - (crc & 1U);
            crc = (crc >> 1U) ^ (0xEDB88320U & mask);
        }
    }
    return ~crc;
}

bool send_packet(uint8_t packet_type,
                 uint16_t width,
                 uint16_t height,
                 uint16_t samples_per_line,
                 uint8_t pixel_format,
                 const uint8_t *payload,
                 uint32_t payload_length) {
    if (payload_length > VGA_PROTOCOL_MAX_PAYLOAD ||
        (payload_length > 0U && payload == nullptr)) {
        return false;
    }

    uint8_t tx[kHeaderSize + VGA_PROTOCOL_MAX_PAYLOAD] = {};
    tx[0] = kMagic0;
    tx[1] = kMagic1;
    tx[2] = VGA_PROTOCOL_VERSION;
    tx[3] = packet_type;
    put_u16_le(&tx[4], kHeaderSize);
    put_u32_le(&tx[6], payload_length);
    put_u32_le(&tx[10], s_sequence++);
    put_u16_le(&tx[14], width);
    put_u16_le(&tx[16], height);
    put_u16_le(&tx[18], samples_per_line);
    tx[20] = pixel_format;
    tx[21] = 0U;
    put_u32_le(&tx[22], crc32_ieee(payload, payload_length));

    if (payload_length > 0U) {
        std::memcpy(&tx[kHeaderSize], payload, payload_length);
    }

    const size_t total_length = kHeaderSize + payload_length;
    const int written = uart_write_bytes(
        kUartPort, reinterpret_cast<const char *>(tx), total_length);
    return written == static_cast<int>(total_length);
}

void send_error(uint16_t error_code) {
    uint8_t payload[2] = {};
    put_u16_le(payload, error_code);
    (void)send_packet(kPacketTypeError, 0, 0, 0, 0, payload, sizeof(payload));
}

void IRAM_ATTR hsync_isr(void * /*arg*/) {
    const int64_t now = esp_timer_get_time();
    portENTER_CRITICAL_ISR(&s_sync_mux);
    if (s_last_hsync_us > 0 && now > s_last_hsync_us) {
        const uint32_t period = static_cast<uint32_t>(now - s_last_hsync_us);
        /* Небольшое скользящее усреднение подавляет джиттер ISR. */
        s_hsync_period_us = s_hsync_period_us == 0
            ? period
            : (s_hsync_period_us * 3U + period) / 4U;
    }
    s_last_hsync_us = now;
    ++s_hsync_count;
    portEXIT_CRITICAL_ISR(&s_sync_mux);
}

void IRAM_ATTR vsync_isr(void * /*arg*/) {
    const int64_t now = esp_timer_get_time();
    portENTER_CRITICAL_ISR(&s_sync_mux);
    if (s_last_vsync_us > 0 && now > s_last_vsync_us) {
        const uint32_t period = static_cast<uint32_t>(now - s_last_vsync_us);
        s_vsync_period_us = s_vsync_period_us == 0
            ? period
            : (s_vsync_period_us * 3U + period) / 4U;
    }
    s_last_vsync_us = now;
    ++s_vsync_count;
    portEXIT_CRITICAL_ISR(&s_sync_mux);
}

esp_err_t init_uart() {
    uart_config_t config = {};
    config.baud_rate = VGA_UART_BAUD_RATE;
    config.data_bits = UART_DATA_8_BITS;
    config.parity = UART_PARITY_DISABLE;
    config.stop_bits = UART_STOP_BITS_1;
    config.flow_ctrl = UART_HW_FLOWCTRL_DISABLE;
    config.source_clk = UART_SCLK_DEFAULT;

    esp_err_t err = uart_driver_install(kUartPort, 2048, 4096, 0, nullptr, 0);
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        return err;
    }
    err = uart_param_config(kUartPort, &config);
    if (err != ESP_OK) {
        return err;
    }
    return uart_set_pin(kUartPort,
                        VGA_UART_TX_GPIO,
                        VGA_UART_RX_GPIO,
                        UART_PIN_NO_CHANGE,
                        UART_PIN_NO_CHANGE);
}

esp_err_t init_sync_inputs() {
    gpio_config_t config = {};
    config.pin_bit_mask = (1ULL << VGA_HSYNC_GPIO) | (1ULL << VGA_VSYNC_GPIO);
    config.mode = GPIO_MODE_INPUT;
    config.pull_up_en = GPIO_PULLUP_DISABLE;
    config.pull_down_en = GPIO_PULLDOWN_DISABLE;
    config.intr_type = GPIO_INTR_NEGEDGE;

    esp_err_t err = gpio_config(&config);
    if (err != ESP_OK) {
        return err;
    }

    err = gpio_install_isr_service(ESP_INTR_FLAG_IRAM);
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        return err;
    }
    err = gpio_isr_handler_add(static_cast<gpio_num_t>(VGA_HSYNC_GPIO), hsync_isr, nullptr);
    if (err != ESP_OK) {
        return err;
    }
    return gpio_isr_handler_add(static_cast<gpio_num_t>(VGA_VSYNC_GPIO), vsync_isr, nullptr);
}

esp_err_t configure_adc_pattern(uint8_t index, int gpio_num) {
    adc_unit_t unit = ADC_UNIT_1;
    adc_channel_t channel = ADC_CHANNEL_0;
    esp_err_t err = adc_continuous_io_to_channel(gpio_num, &unit, &channel);
    if (err != ESP_OK || unit != ADC_UNIT_1) {
        return err == ESP_OK ? ESP_ERR_INVALID_ARG : err;
    }

#if VGA_ADC_ATTENUATION_DB == 12
    s_adc_pattern[index].atten = ADC_ATTEN_DB_12;
#else
#error "Unsupported VGA_ADC_ATTENUATION_DB for this firmware target"
#endif
    s_adc_pattern[index].channel = static_cast<uint8_t>(channel);
    s_adc_pattern[index].unit = static_cast<uint8_t>(ADC_UNIT_1);
    s_adc_pattern[index].bit_width = SOC_ADC_DIGI_MAX_BITWIDTH;
    return ESP_OK;
}

esp_err_t init_adc() {
    esp_err_t err = configure_adc_pattern(0, VGA_ADC_GPIO_R);
    if (err != ESP_OK) return err;
    err = configure_adc_pattern(1, VGA_ADC_GPIO_G);
    if (err != ESP_OK) return err;
    err = configure_adc_pattern(2, VGA_ADC_GPIO_B);
    if (err != ESP_OK) return err;

    adc_continuous_handle_cfg_t handle_config = {};
    handle_config.max_store_buf_size = VGA_ADC_DMA_POOL_BYTES;
    handle_config.conv_frame_size = VGA_ADC_DMA_FRAME_BYTES;
    handle_config.flags.flush_pool = 1;

    err = adc_continuous_new_handle(&handle_config, &s_adc_handle);
    if (err != ESP_OK) {
        s_adc_handle = nullptr;
        return err;
    }

    adc_continuous_config_t adc_config = {};
    adc_config.sample_freq_hz = VGA_ADC_SAMPLE_RATE_HZ;
    adc_config.conv_mode = ADC_CONV_SINGLE_UNIT_1;
    adc_config.format = ADC_DIGI_OUTPUT_FORMAT_TYPE2;
    adc_config.pattern_num = 3;
    adc_config.adc_pattern = s_adc_pattern;

    err = adc_continuous_config(s_adc_handle, &adc_config);
    if (err != ESP_OK) {
        (void)adc_continuous_deinit(s_adc_handle);
        s_adc_handle = nullptr;
        return err;
    }
    return adc_continuous_start(s_adc_handle);
}

void reset_interval_stats() {
    for (size_t i = 0; i < 3; ++i) {
        s_min[i] = 0xFFFFU;
        s_max[i] = 0U;
    }
    s_interval_adc_samples = 0U;
}

void flush_sample_block() {
    if (s_sample_pairs == 0U) {
        return;
    }

    put_u32_le(&s_sample_payload[0], VGA_ADC_SAMPLE_RATE_HZ / VGA_SAMPLE_DECIMATION);
    put_u16_le(&s_sample_payload[4], s_sample_pairs);
    s_sample_payload[6] = 3U;
    s_sample_payload[7] = 0U;

    const uint32_t payload_length =
        static_cast<uint32_t>(kSamplePrefixSize + s_sample_pairs * 2U);
    (void)send_packet(kPacketTypeSampleBlock,
                      s_sample_pairs,
                      1,
                      s_sample_pairs,
                      0,
                      s_sample_payload,
                      payload_length);
    s_sample_pairs = 0U;
}

void process_adc_results(const uint8_t *buffer, uint32_t length) {
    for (uint32_t offset = 0; offset + SOC_ADC_DIGI_RESULT_BYTES <= length;
         offset += SOC_ADC_DIGI_RESULT_BYTES) {
        const auto *result = reinterpret_cast<const adc_digi_output_data_t *>(
            &buffer[offset]);
        const uint32_t channel = result->type2.channel;
        const uint16_t value = static_cast<uint16_t>(result->type2.data & 0x0FFFU);

        uint8_t logical_channel = 0xFFU;
        if (channel == s_adc_pattern[0].channel) logical_channel = 0U;
        if (channel == s_adc_pattern[1].channel) logical_channel = 1U;
        if (channel == s_adc_pattern[2].channel) logical_channel = 2U;
        if (logical_channel > 2U) {
            continue;
        }

        s_min[logical_channel] = std::min(s_min[logical_channel], value);
        s_max[logical_channel] = std::max(s_max[logical_channel], value);
        ++s_interval_adc_samples;

        ++s_decimation_counter;
        if ((s_decimation_counter % VGA_SAMPLE_DECIMATION) == 0U) {
            const size_t pos = kSamplePrefixSize + s_sample_pairs * 2U;
            s_sample_payload[pos] = logical_channel;
            s_sample_payload[pos + 1U] = static_cast<uint8_t>(value >> 4U);
            ++s_sample_pairs;
            if (s_sample_pairs >= VGA_SAMPLE_BLOCK_PAIRS) {
                flush_sample_block();
            }
        }
    }
}

void send_telemetry() {
    uint32_t hsync_count = 0;
    uint32_t vsync_count = 0;
    uint32_t hsync_period = 0;
    uint32_t vsync_period = 0;

    portENTER_CRITICAL(&s_sync_mux);
    hsync_count = s_hsync_count;
    vsync_count = s_vsync_count;
    hsync_period = s_hsync_period_us;
    vsync_period = s_vsync_period_us;
    portEXIT_CRITICAL(&s_sync_mux);

    uint8_t payload[40] = {};
    const uint32_t uptime_ms = static_cast<uint32_t>(esp_timer_get_time() / 1000);
    put_u32_le(&payload[0], uptime_ms);
    put_u32_le(&payload[4], hsync_count);
    put_u32_le(&payload[8], vsync_count);
    put_u32_le(&payload[12], hsync_period);
    put_u32_le(&payload[16], vsync_period);
    put_u32_le(&payload[20], VGA_ADC_SAMPLE_RATE_HZ);
    put_u16_le(&payload[24], s_min[0]);
    put_u16_le(&payload[26], s_max[0]);
    put_u16_le(&payload[28], s_min[1]);
    put_u16_le(&payload[30], s_max[1]);
    put_u16_le(&payload[32], s_min[2]);
    put_u16_le(&payload[34], s_max[2]);
    put_u32_le(&payload[36], s_interval_adc_samples);

    (void)send_packet(kPacketTypeTelemetry, 0, 0, 0, 0, payload, sizeof(payload));
    reset_interval_stats();
}

void recover_adc() {
    send_error(0x0002U);
    if (s_adc_handle != nullptr) {
        (void)adc_continuous_stop(s_adc_handle);
        (void)adc_continuous_deinit(s_adc_handle);
        s_adc_handle = nullptr;
    }
    vTaskDelay(pdMS_TO_TICKS(100));
    const esp_err_t err = init_adc();
    if (err != ESP_OK) {
        send_error(static_cast<uint16_t>(err));
    }
}

}  // namespace

extern "C" void app_main(void) {
    /* UART используется как бинарный канал, поэтому штатные логи отключены. */
    esp_log_level_set("*", ESP_LOG_NONE);

    if (init_uart() != ESP_OK) {
        while (true) vTaskDelay(pdMS_TO_TICKS(1000));
    }
    if (init_sync_inputs() != ESP_OK) {
        send_error(0x0001U);
    }

    esp_err_t adc_error = init_adc();
    if (adc_error != ESP_OK) {
        send_error(static_cast<uint16_t>(adc_error));
    }

    uint8_t adc_buffer[VGA_ADC_DMA_FRAME_BYTES] = {};
    uint64_t last_telemetry_ms = static_cast<uint64_t>(esp_timer_get_time() / 1000);

    while (true) {
        if (s_adc_handle == nullptr) {
            vTaskDelay(pdMS_TO_TICKS(1000));
            adc_error = init_adc();
            if (adc_error != ESP_OK) {
                send_error(static_cast<uint16_t>(adc_error));
                continue;
            }
        }

        uint32_t bytes_read = 0;
        const esp_err_t read_error = adc_continuous_read(
            s_adc_handle,
            adc_buffer,
            sizeof(adc_buffer),
            &bytes_read,
            VGA_ADC_READ_TIMEOUT_MS);

        if (read_error == ESP_OK && bytes_read > 0U) {
            process_adc_results(adc_buffer, bytes_read);
        } else if (read_error == ESP_ERR_INVALID_STATE) {
            /* Переполнение DMA pool: перезапускаем ADC, не продолжая с повреждённым потоком. */
            recover_adc();
        } else if (read_error != ESP_OK && read_error != ESP_ERR_TIMEOUT) {
            send_error(static_cast<uint16_t>(read_error));
            vTaskDelay(pdMS_TO_TICKS(10));
        }

        const uint64_t now_ms = static_cast<uint64_t>(esp_timer_get_time() / 1000);
        if (now_ms - last_telemetry_ms >= VGA_TELEMETRY_INTERVAL_MS) {
            flush_sample_block();
            send_telemetry();
            last_telemetry_ms = now_ms;
        }
    }
}
