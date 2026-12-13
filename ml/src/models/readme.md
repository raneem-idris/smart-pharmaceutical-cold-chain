# Machine Learning

## Purpose

Detect abnormal pharmaceutical storage conditions.

## Input Features

- Temperature
- Humidity
- Pressure
- Temperature difference
- Temperature velocity
- Inventory changes

## Processing

Raw telemetry
      ↓
Data cleaning
      ↓
Feature engineering
      ↓
Sliding window
      ↓
ML model
      ↓
Anomaly score
      ↓
Incident classification

## Incident Categories

NORMAL_OPERATION
HEAT_EXCURSION
FREEZING_EXCURSION
DOOR_AJAR_SEAL_BREACH
SENSOR_DRIFT_HARDWARE_FAULT
UNAUTHORIZED_STOCK_REMOVAL