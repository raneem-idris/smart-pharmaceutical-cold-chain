#include <WiFi.h>
#include <WiFiClient.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <PubSubClient.h>
#include <SPI.h>
#include <MFRC522.h>
#include <DHT.h>
#include <math.h>
#include <string.h>

#include "configuration.h"

// ================= SIMULATION CONFIG =====

#define SIMULATE_FEATURES true
static const char* FILENAME_TYPE = "2DT"; // Options: "1D", "2DT", "2DB"

// ================= PINS ==================

#define RFID_SS 5
#define RFID_RST 27

#define DHT_PIN 26
#define DHT_COLD_PIN 13
#define DHT_TYPE DHT11

#define RELAY_PIN 25
#define LED_PIN 4

// Active LOW relay
#define RELAY_ON LOW
#define RELAY_OFF HIGH

// ================= OBJECTS ===============

MFRC522 rfid(RFID_SS, RFID_RST);

DHT dht(DHT_PIN, DHT_TYPE);
DHT dhtCold(DHT_COLD_PIN, DHT_TYPE);

WiFiClientSecure secureClient;
PubSubClient mqttClient(secureClient);
WiFiClient plainHttpClient;

enum ActiveProtocol {
  PROTOCOL_NONE,
  PROTOCOL_MQTT,
  PROTOCOL_HTTP
};

ActiveProtocol activeProtocol = PROTOCOL_NONE;
unsigned long lastMqttRetryMs = 0;
unsigned long lastWifiRetryMs = 0;

// ================= SENSOR DATA ===========

struct SensorData {
  String rfidUID = "";
  String cardType = "";

  float elapsedMinutes = 0.0f; // Time

  float dhtTemperature = 0.0f; // T_AMB
  float humidity = 0.0f;       // RH_AMB

  float coldTemperature = 0.0f; // T_MS
  float coldHumidity = 0.0f;    // RH_MS
};

SensorData sensorData;

SemaphoreHandle_t dataMutex;

volatile bool shutdownRequested = false;
unsigned long simStartMs = 0;

// ================= RELAY SETUP ===========

void setupRelay() {

  pinMode(RELAY_PIN, OUTPUT);

  digitalWrite(RELAY_PIN, RELAY_ON);

  Serial.println("RELAY ON");
  Serial.println("Fan and Peltier are running");
}

// ================= RFID SETUP ============

void setupRFID() {

  SPI.begin(18, 19, 23);
  rfid.PCD_Init();

  Serial.println("RFID Ready");
}

// ================= DHT SETUP =============

void setupDHT() {

  dht.begin();
  dhtCold.begin();

  Serial.println("Original DHT11 Ready - GPIO 26");
  Serial.println("Cold DHT11 Ready - GPIO 13");
}

// ================= RFID UID ==============

String getRFIDUID() {

  String uid = "";

  for (byte i = 0; i < rfid.uid.size; i++) {

    if (rfid.uid.uidByte[i] < 0x10) {
      uid += "0";
    }

    uid += String(rfid.uid.uidByte[i], HEX);

    if (i < rfid.uid.size - 1) {
      uid += ":";
    }
  }

  uid.toUpperCase();

  return uid;
}

// ================= READ RFID =============

void readRFID() {

  if (!rfid.PICC_IsNewCardPresent()) return;
  if (!rfid.PICC_ReadCardSerial()) return;

  String uid = getRFIDUID();

  MFRC522::PICC_Type type =
      rfid.PICC_GetType(rfid.uid.sak);

  String cardType = rfid.PICC_GetTypeName(type);

  if (xSemaphoreTake(dataMutex, portMAX_DELAY)) {

    sensorData.rfidUID = uid;
    sensorData.cardType = cardType;

    xSemaphoreGive(dataMutex);
  }

  Serial.println("\n========== RFID ==========");

  Serial.print("UID: ");
  Serial.println(uid);

  Serial.print("Card Type: ");
  Serial.println(cardType);

  rfid.PICC_HaltA();
  rfid.PCD_StopCrypto1();
}

// ================= SIMULATE FEATURES =====

void simulateSensorFeatures() {

  float elapsedMin = (millis() - simStartMs) / 60000.0f;

  // Ambient air (T_AMB, RH_AMB) around ~26 C and ~55% RH
  float tAmb = 26.0f + 2.0f * sinf(elapsedMin * 0.1f);
  float rhAmb = 55.0f + 5.0f * cosf(elapsedMin * 0.08f);

  // Middle/cold zone (T_MS, RH_MS) cooling toward ~4 C while cooling is active
  float tMs = 4.0f + (tAmb - 4.0f) * expf(-elapsedMin / 30.0f);
  float rhMs = 78.0f + 4.0f * sinf(elapsedMin * 0.12f);

  if (xSemaphoreTake(dataMutex, portMAX_DELAY)) {

    sensorData.elapsedMinutes = elapsedMin;
    sensorData.dhtTemperature = tAmb;
    sensorData.humidity = rhAmb;
    sensorData.coldTemperature = tMs;
    sensorData.coldHumidity = rhMs;

    xSemaphoreGive(dataMutex);
  }

  Serial.println("\n========== SIMULATED FEATURES ==========");
  Serial.print("Time: ");
  Serial.println(elapsedMin, 2);
  Serial.print("T_AMB: ");
  Serial.print(tAmb, 2);
  Serial.println(" C");
  Serial.print("RH_AMB: ");
  Serial.print(rhAmb, 2);
  Serial.println(" %");
  Serial.print("T_MS: ");
  Serial.print(tMs, 2);
  Serial.println(" C");
  Serial.print("RH_MS: ");
  Serial.print(rhMs, 2);
  Serial.println(" %");
}

// ================= READ DHT11 ============

void readDHT() {

  float temperature = dht.readTemperature();
  float humidity = dht.readHumidity();

  if (isnan(temperature) || isnan(humidity)) {

    Serial.println("Original DHT11 reading failed!");
    return;
  }

  float elapsedMin = (millis() - simStartMs) / 60000.0f;

  if (xSemaphoreTake(dataMutex, portMAX_DELAY)) {

    sensorData.elapsedMinutes = elapsedMin;
    sensorData.dhtTemperature = temperature;
    sensorData.humidity = humidity;

    xSemaphoreGive(dataMutex);
  }

  Serial.println("\n========== ORIGINAL DHT11 ==========");

  Serial.print("T_AMB: ");
  Serial.print(temperature);
  Serial.println(" C");

  Serial.print("RH_AMB: ");
  Serial.print(humidity);
  Serial.println(" %");
}

// ================= READ COLD DHT11 =======

void readColdDHT() {

  float temperature = dhtCold.readTemperature();
  float humidity = dhtCold.readHumidity();

  if (isnan(temperature) || isnan(humidity)) {

    Serial.println("Cold DHT11 reading failed!");
    return;
  }

  float elapsedMin = (millis() - simStartMs) / 60000.0f;

  if (xSemaphoreTake(dataMutex, portMAX_DELAY)) {

    sensorData.elapsedMinutes = elapsedMin;
    sensorData.coldTemperature = temperature;
    sensorData.coldHumidity = humidity;

    xSemaphoreGive(dataMutex);
  }

  Serial.println("\n========== COLD DHT11 ==========");

  Serial.print("T_MS: ");
  Serial.print(temperature);
  Serial.println(" C");

  Serial.print("RH_MS: ");
  Serial.print(humidity);
  Serial.println(" %");
}

// ================= SENSOR TASK ===========

void sensorTask(void *parameter) {

  while (!shutdownRequested) {

    readRFID();

#if SIMULATE_FEATURES
    simulateSensorFeatures();
#else
    readDHT();
    readColdDHT();
#endif

    Serial.println("\n========== SENSOR CYCLE COMPLETE ==========");

    vTaskDelay(pdMS_TO_TICKS(2000));
  }

  vTaskDelete(NULL);
}

// ================= WIFI SETUP =============

void connectWiFi() {

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  Serial.print("Connecting to Wi-Fi");

  while (WiFi.status() != WL_CONNECTED &&
         !shutdownRequested) {

    vTaskDelay(pdMS_TO_TICKS(500));
    Serial.print(".");
  }

  if (WiFi.status() == WL_CONNECTED) {

    Serial.println("\nWi-Fi connected");
    Serial.println(WiFi.localIP());
  }
}

// ================= MQTT CONNECTION =======

bool tryConnectMQTT() {

  if (mqttClient.connected()) {
    return true;
  }

  if (WiFi.status() != WL_CONNECTED || shutdownRequested) {
    return false;
  }

  String clientId =
      "ESP32-Warehouse-" + WiFi.macAddress();

  Serial.println("Connecting to HiveMQ Cloud...");

  if (mqttClient.connect(
          clientId.c_str(),
          MQTT_USERNAME,
          MQTT_PASSWORD)) {

    Serial.println("HiveMQ connected!");
    return true;

  } else {

    Serial.print("MQTT connection failed, state: ");
    Serial.println(mqttClient.state());
    return false;
  }
}

// ================= JSON PAYLOAD ==========

String buildSensorJson(const SensorData &data) {

  String json = "{";

  json += "\"Time\":" + String(data.elapsedMinutes, 2) + ",";
  json += "\"T_MS\":" + String(data.coldTemperature, 2) + ",";
  json += "\"RH_MS\":" + String(data.coldHumidity, 2) + ",";
  json += "\"T_AMB\":" + String(data.dhtTemperature, 2) + ",";
  json += "\"RH_AMB\":" + String(data.humidity, 2) + ",";
  json += "\"Filename\":\"" + String(FILENAME_TYPE) + "\"";

  json += "}";

  return json;
}

// ================= HTTP FALLBACK =========

bool sendViaHTTP(const String &json) {

  if (shutdownRequested) {
    return false;
  }

  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("HTTP POST skipped: Wi-Fi disconnected.");
    return false;
  }

  if (HTTP_SERVER_URL == nullptr || HTTP_SERVER_URL[0] == '\0') {
    Serial.println("HTTP fallback active, but HTTP_SERVER_URL is not configured.");
    Serial.println("Configure HTTP_SERVER_URL in configuration.h (plain http://...) to send data to a receiving HTTP server.");
    return false;
  }

  if (strncmp(HTTP_SERVER_URL, "https://", 8) == 0) {
    Serial.println("HTTP fallback error: HTTPS is not enabled. Set a plain http:// URL in HTTP_SERVER_URL.");
    return false;
  }

  if (strncmp(HTTP_SERVER_URL, "http://", 7) != 0) {
    Serial.println("HTTP fallback error: HTTP_SERVER_URL must start with http://");
    return false;
  }

  HTTPClient http;
  http.setConnectTimeout(HTTP_CONNECT_TIMEOUT_MS);
  http.setTimeout(HTTP_RESPONSE_TIMEOUT_MS);

  Serial.print("HTTP POST URL: ");
  Serial.println(HTTP_SERVER_URL);

  if (!http.begin(plainHttpClient, HTTP_SERVER_URL)) {
    Serial.println("HTTP POST error: failed to initialize HTTP client.");
    return false;
  }

  http.addHeader("Content-Type", "application/json");

  int httpCode = http.POST(json);

  if (httpCode > 0) {

    String response = http.getString();

    Serial.print("HTTP POST status code: ");
    Serial.println(httpCode);

    Serial.print("HTTP response: ");
    Serial.println(response);

    bool success = (httpCode >= 200 && httpCode < 300);

    if (!success) {
      Serial.println("HTTP POST failed: server returned non-2xx status code.");
    }

    http.end();
    return success;

  } else {

    Serial.print("HTTP POST failed, error: ");
    Serial.print(httpCode);
    Serial.print(" (");
    Serial.print(http.errorToString(httpCode));
    Serial.println(")");

    http.end();
    return false;
  }
}

// ================= PUBLISH DATA ===========

void publishSensorData(const SensorData &data) {

  if (shutdownRequested) {
    return;
  }

  if (WiFi.status() != WL_CONNECTED) {
    activeProtocol = PROTOCOL_NONE;
    Serial.println("Active protocol: NONE (Wi-Fi disconnected)");
    return;
  }

  String json = buildSensorJson(data);

  if (mqttClient.connected()) {
    mqttClient.loop();
  }

  bool mqttReady = mqttClient.connected();

  if (!mqttReady) {
    unsigned long now = millis();
    if (lastMqttRetryMs == 0 || (now - lastMqttRetryMs) >= MQTT_RETRY_INTERVAL_MS) {
      lastMqttRetryMs = now;
      mqttReady = tryConnectMQTT();
    }
  }

  if (mqttReady) {

    if (activeProtocol == PROTOCOL_HTTP) {
      Serial.println("MQTT recovered! Switching back from HTTP fallback to MQTT.");
    }

    activeProtocol = PROTOCOL_MQTT;
    Serial.println("Active protocol: MQTT (HiveMQ Cloud)");

    bool success = mqttClient.publish(
        MQTT_TOPIC,
        json.c_str()
    );

    if (success) {

      Serial.println("\nHiveMQ publish successful");

      Serial.print("Topic: ");
      Serial.println(MQTT_TOPIC);

      Serial.print("JSON: ");
      Serial.println(json);

      return;

    } else {

      Serial.println("HiveMQ publish failed!");
      mqttClient.disconnect();
      lastMqttRetryMs = millis();
      Serial.println("Activating HTTP fallback...");
    }

  } else {

    if (activeProtocol != PROTOCOL_HTTP) {
      Serial.println("MQTT unavailable. Activating HTTP fallback...");
    }
  }

  activeProtocol = PROTOCOL_HTTP;
  Serial.println("Active protocol: HTTP (Fallback)");
  Serial.print("JSON: ");
  Serial.println(json);

  sendViaHTTP(json);
}

// ================= NETWORK TASK ==========

void networkTask(void *parameter) {

  Serial.printf(
      "Network task running on Core: %d\n",
      xPortGetCoreID()
  );

  while (!shutdownRequested) {

    if (WiFi.status() != WL_CONNECTED) {
      unsigned long now = millis();
      if (lastWifiRetryMs == 0 || (now - lastWifiRetryMs) >= 5000) {
        lastWifiRetryMs = now;
        Serial.println("Wi-Fi disconnected. Attempting reconnect...");
        WiFi.reconnect();
      }
    }

    if (shutdownRequested) break;

    if (mqttClient.connected()) {
      mqttClient.loop();
    }

    SensorData data;

    if (xSemaphoreTake(dataMutex, portMAX_DELAY)) {

      data = sensorData;

      xSemaphoreGive(dataMutex);
    }

    Serial.println("\n========== NETWORK TASK ==========");

    Serial.print("Time: ");
    Serial.println(data.elapsedMinutes, 2);

    Serial.print("T_MS: ");
    Serial.print(data.coldTemperature);
    Serial.println(" C");

    Serial.print("RH_MS: ");
    Serial.print(data.coldHumidity);
    Serial.println(" %");

    Serial.print("T_AMB: ");
    Serial.print(data.dhtTemperature);
    Serial.println(" C");

    Serial.print("RH_AMB: ");
    Serial.print(data.humidity);
    Serial.println(" %");

    Serial.print("Filename: ");
    Serial.println(FILENAME_TYPE);

    publishSensorData(data);

    Serial.println("==================================");

    vTaskDelay(pdMS_TO_TICKS(3000));
  }

  mqttClient.disconnect();
  WiFi.disconnect(true);

  Serial.println("Network task stopped");

  vTaskDelete(NULL);
}

// ================= MAIN SETUP ============

void setup() {

  Serial.begin(115200);
  delay(500);

  simStartMs = millis();

  // Relay ON immediately
  setupRelay();

  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, HIGH);

  dataMutex = xSemaphoreCreateMutex();

  if (dataMutex == NULL) {

    Serial.println("Failed to create mutex!");

    digitalWrite(RELAY_PIN, RELAY_OFF);

    while (true) {
      delay(1000);
    }
  }

  setupRFID();
  setupDHT();

  connectWiFi();

  secureClient.setInsecure();

  mqttClient.setServer(MQTT_HOST, MQTT_PORT);
  mqttClient.setBufferSize(512);
  mqttClient.setKeepAlive(60);
  mqttClient.setSocketTimeout(5);

  Serial.println("\n==================================");
  Serial.println("WAREHOUSE SYSTEM READY");
  Serial.print("Simulation Mode: ");
  Serial.println(SIMULATE_FEATURES ? "ON" : "OFF");
  Serial.println("Relay: ON");
  Serial.println("Fan: ON");
  Serial.println("Peltier: ON");
  Serial.println("All sensors initialized");
  Serial.println("Type Q to shut down");
  Serial.println("==================================");

  // Core 0: Sensors
  xTaskCreatePinnedToCore(
      sensorTask,
      "Sensor Task",
      4096,
      NULL,
      1,
      NULL,
      0
  );

  // Core 1: MQTT
  xTaskCreatePinnedToCore(
      networkTask,
      "MQTT Network Task",
      8192,
      NULL,
      1,
      NULL,
      1
  );
}

// ================= MAIN LOOP =============

void loop() {

  if (Serial.available()) {

    char command = Serial.read();

    if (command == 'Q' || command == 'q') {

      Serial.println("\nSYSTEM SHUTDOWN REQUESTED");

      shutdownRequested = true;

      digitalWrite(RELAY_PIN, RELAY_OFF);
      digitalWrite(LED_PIN, LOW);

      Serial.println("Relay OFF");
      Serial.println("Fan OFF");
      Serial.println("Peltier OFF");
      Serial.println("System stopped");

      while (true) {
        delay(1000);
      }
    }
  }

  vTaskDelay(pdMS_TO_TICKS(100));
}