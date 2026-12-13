"""MQTT subscriber daemon (primary path).

Listens on MQTT_TOPIC (warehouse/sensors on HiveMQ Cloud) and stores every valid reading.

Run:  python -m app.mqtt_subscriber   (from the backend/ folder)
"""
import json
import logging
import ssl

import paho.mqtt.client as mqtt
from pydantic import ValidationError

from . import config
from .db import TelemetryRepository, ensure_schema
from .schemas import FirmwareReading
from .service import save_reading

log = logging.getLogger("mqtt_subscriber")


def handle_message(raw: bytes, repo) -> bool:
    """Validate and store one MQTT message. Returns True when stored."""
    try:
        reading = FirmwareReading.model_validate(json.loads(raw))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        log.warning("Rejected message: not valid JSON (%s)", exc)
        return False
    except ValidationError as exc:
        log.warning("Rejected message: %s", exc.errors(include_url=False))
        return False
    row = save_reading(reading, repo, connection_type="MQTT")
    log.info("Stored reading id=%s device=%s chamber=%s ambient=%s alert=%s",
             row["id"], row["device_id"], row["temperature"], row["ambient_temperature"], row["is_alert"])
    return True


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ensure_schema(retries=20)
    repo = TelemetryRepository()

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=config.MQTT_CLIENT_ID)
    if config.MQTT_USERNAME:
        client.username_pw_set(config.MQTT_USERNAME, config.MQTT_PASSWORD)
    if config.MQTT_TLS:
        client.tls_set(ca_certs=config.MQTT_CA_CERT, tls_version=ssl.PROTOCOL_TLS_CLIENT)

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            log.error("MQTT connection to %s:%s failed: %s", config.MQTT_HOST, config.MQTT_PORT, reason_code)
            return
        log.info("Connected to %s:%s as %s, subscribing to %s",
                 config.MQTT_HOST, config.MQTT_PORT, config.MQTT_CLIENT_ID, config.MQTT_TOPIC)
        client.subscribe(config.MQTT_TOPIC, qos=1)

    def on_message(client, userdata, msg):
        try:
            handle_message(msg.payload, repo)
        except Exception:
            log.exception("Failed to store message from %s", msg.topic)

    client.on_connect = on_connect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    log.info("Connecting to %s:%s (TLS %s)", config.MQTT_HOST, config.MQTT_PORT, "on" if config.MQTT_TLS else "off")
    # connect_async + retry_first_connection: keep retrying if the broker or network is not up yet.
    client.connect_async(config.MQTT_HOST, config.MQTT_PORT, keepalive=60)
    client.loop_forever(retry_first_connection=True)


if __name__ == "__main__":
    main()
