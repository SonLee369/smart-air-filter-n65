#include "network.h"
#include <atomic>
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_netif_sntp.h"
#include "esp_wifi.h"
#include "mqtt_client.h"
#include "nvs_flash.h"
#include "secrets.h"

static constexpr char STATUS[] = "cotloc/gw/status";
static QueueHandle_t commands;
static esp_mqtt_client_handle_t mqtt;
static std::atomic_bool connected{false};

static void mqttEvent(void *, esp_event_base_t, int32_t id, void *arg) {
    auto *event = static_cast<esp_mqtt_event_t *>(arg);
    switch (id) {
    case MQTT_EVENT_CONNECTED:
        connected = true;
        esp_mqtt_client_publish(mqtt, STATUS, "online", 0, 1, 1);
        if (esp_mqtt_client_subscribe(mqtt, "cotloc/+/cmd", 0) < 0)
            printf("#MQTT subscribe fail\n");
        printf("#MQTT connected\n");
        break;
    case MQTT_EVENT_DISCONNECTED:
        connected = false;
        printf("#MQTT disconnected\n");
        break;
    case MQTT_EVENT_DATA: {
        // Không điều khiển SPI trong task MQTT. Chỉ nhận trọn lệnh ngắn trong một sự kiện.
        Command cmd{};
        if (!event->topic || !event->data || event->current_data_offset ||
            event->data_len != event->total_data_len ||
            !decodeCommand({event->topic, size_t(event->topic_len)},
                           {event->data, size_t(event->data_len)}, cmd)) {
            printf("#CMD_BAD\n");
        } else if (xQueueSend(commands, &cmd, 0) != pdTRUE) {
            printf("#CMD queue full\n");
        }
        break;
    }
    default: break;
    }
}

static void wifiEvent(void *, esp_event_base_t base, int32_t id, void *data) {
    if (base == WIFI_EVENT && (id == WIFI_EVENT_STA_START || id == WIFI_EVENT_STA_DISCONNECTED)) {
        if (id == WIFI_EVENT_STA_DISCONNECTED)
            printf("#WIFI disconnected reason=%u\n", static_cast<wifi_event_sta_disconnected_t *>(data)->reason);
        ESP_ERROR_CHECK_WITHOUT_ABORT(esp_wifi_connect());
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        auto *event = static_cast<ip_event_got_ip_t *>(data);
        printf("#WIFI ok ip " IPSTR ", broker %s:%d\n", IP2STR(&event->ip_info.ip), MQTT_HOST, MQTT_PORT);
        // ESP-MQTT và SNTP tự kết nối lại sau khi mất Wi-Fi.
        static bool started = false;
        if (!started) {
            esp_sntp_config_t sntp = ESP_NETIF_SNTP_DEFAULT_CONFIG("pool.ntp.org");
            ESP_ERROR_CHECK(esp_netif_sntp_init(&sntp));
            ESP_ERROR_CHECK(esp_mqtt_client_start(mqtt));
            started = true;
        }
    }
}

void startNetwork() {
    ESP_ERROR_CHECK(nvs_flash_init());
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    ESP_ERROR_CHECK(esp_netif_create_default_wifi_sta() ? ESP_OK : ESP_FAIL);

    commands = xQueueCreate(8, sizeof(Command));
    ESP_ERROR_CHECK(commands ? ESP_OK : ESP_ERR_NO_MEM);
    esp_mqtt_client_config_t config{};
    config.broker.address.hostname = MQTT_HOST;
    config.broker.address.port = MQTT_PORT;
    config.broker.address.transport = MQTT_TRANSPORT_OVER_TCP;
    config.credentials.client_id = "cotloc-gw1";
    config.credentials.username = MQTT_USER;
    config.credentials.authentication.password = MQTT_PASS;
    config.session.last_will.topic = STATUS;
    config.session.last_will.msg = "offline";
    config.session.last_will.qos = 1;
    config.session.last_will.retain = 1;
    config.session.keepalive = 15;
    config.network.reconnect_timeout_ms = 5000;
    mqtt = esp_mqtt_client_init(&config);
    ESP_ERROR_CHECK(mqtt ? ESP_OK : ESP_ERR_NO_MEM);
    ESP_ERROR_CHECK(esp_mqtt_client_register_event(mqtt, MQTT_EVENT_ANY, mqttEvent, nullptr));

    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, wifiEvent, nullptr));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, wifiEvent, nullptr));
    wifi_config_t wifi{};
    static_assert(sizeof(WIFI_SSID) - 1 <= sizeof wifi.sta.ssid);
    static_assert(sizeof(WIFI_PASS) - 1 <= sizeof wifi.sta.password);
    memcpy(wifi.sta.ssid, WIFI_SSID, sizeof(WIFI_SSID) - 1);
    memcpy(wifi.sta.password, WIFI_PASS, sizeof(WIFI_PASS) - 1);
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi));
    ESP_ERROR_CHECK(esp_wifi_start());
}

bool nextCommand(Command &cmd) {
    return xQueueReceive(commands, &cmd, 0) == pdTRUE;
}

void publishTelemetry(const Telemetry &t, const NodeState &state, float rssi, float snr) {
    char topic[32], json[512];
    snprintf(topic, sizeof topic, "cotloc/%u/telemetry", t.node);
    int len = formatTelemetry(json, sizeof json, t, state, rssi, snr, time(nullptr));
    if (len < 0 || !connected || esp_mqtt_client_enqueue(mqtt, topic, json, len, 0, 0, true) < 0)
        printf("#MQTT publish fail\n");
}
