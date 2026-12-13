#pragma once

const char* WIFI_SSID = "WE_4239A0";
const char* WIFI_PASSWORD = "n3b25497";

const char* MQTT_HOST =
    "0bc303f2494747af9a37b4164d735f1f.s1.eu.hivemq.cloud";

const int MQTT_PORT = 8883;

const char* MQTT_USERNAME = "raneem.mqtt.data";
const char* MQTT_PASSWORD = "raneemmqttdata";

const char* MQTT_TOPIC = "warehouse/sensors";

// Plain HTTP fallback configuration (leave empty "" until a receiving HTTP server is configured)
// Example format: "http://<SERVER_IP>:<PORT>/<ENDPOINT>"
const char* HTTP_SERVER_URL = "";

const int HTTP_CONNECT_TIMEOUT_MS = 3000;
const int HTTP_RESPONSE_TIMEOUT_MS = 5000;
const unsigned long MQTT_RETRY_INTERVAL_MS = 10000;