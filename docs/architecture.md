# System Architecture

## Hardware Layer

ESP32
├── DHT22
├── BMP280
├── Reed Switch
├── MFRC522 #1
└── MFRC522 #2

## Communication Layer

MQTT/TLS
   ↓
HTTPS fallback
   ↓
Offline storage

## Backend Layer

FastAPI
├── MQTT subscriber
├── REST API
├── Data validation
└── ML service

## Storage Layer

PostgreSQL

## Application Layer

React Dashboard