idf_component_register(SRCS "main.cpp" "network.cpp" INCLUDE_DIRS "../../include"
                       PRIV_REQUIRES esp_wifi esp_event esp_netif nvs_flash esp_timer esp_driver_gpio)
