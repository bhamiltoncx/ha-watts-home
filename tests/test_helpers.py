"""Unit tests for the shared helpers."""

from __future__ import annotations

from custom_components.watts_home.helpers import (
    device_dehumidifier,
    device_humidifier,
    device_model_name,
)
from custom_components.watts_home.models import WattsDevice


def _device(model: str, device_type: str | None = None) -> WattsDevice:
    payload: dict[str, object] = {
        "deviceId": "d1",
        "name": "Device",
        "modelNumber": model,
        "isConnected": True,
    }
    if device_type is not None:
        payload["deviceType"] = device_type
    return WattsDevice.model_validate(payload)


class TestDeviceModelName:
    def test_known_thermostat_uses_its_catalogue_name(self) -> None:
        assert device_model_name(_device("562", "Thermostat")) == (
            "Tekmar WiFi Thermostat 562"
        )

    def test_setpoint_control_170_uses_its_catalogue_name(self) -> None:
        assert device_model_name(_device("170", "Setpoint")) == (
            "Tekmar Wi-Fi Setpoint Control 170"
        )

    def test_unknown_model_is_named_by_its_device_type(self) -> None:
        assert device_model_name(_device("999", "Setpoint")) == "Tekmar Setpoint 999"

    def test_unknown_model_without_device_type_is_named_by_number(self) -> None:
        assert device_model_name(_device("999")) == "Tekmar 999"


def _humidity_device(hum_active: int | None, dehum_active: int | None) -> WattsDevice:
    data: dict[str, object] = {}
    if hum_active is not None:
        data["Hum"] = {
            "Active": hum_active,
            "Val": 30,
            "Min": 10,
            "Max": 80,
            "Steps": 1,
        }
    if dehum_active is not None:
        data["Dehum"] = {
            "Active": dehum_active,
            "Val": 60,
            "Min": 20,
            "Max": 90,
            "Steps": 1,
        }
    return WattsDevice.model_validate(
        {
            "deviceId": "d1",
            "name": "Device",
            "modelNumber": "563",
            "isConnected": True,
            "data": data,
        }
    )


class TestHumidityControls:
    def test_humidifier_only_hides_the_dehumidifier(self) -> None:
        d = _humidity_device(hum_active=1, dehum_active=0)
        hum = device_humidifier(d)
        assert hum is not None and hum.val == 30
        assert device_dehumidifier(d) is None

    def test_dehumidifier_only_hides_the_humidifier(self) -> None:
        d = _humidity_device(hum_active=0, dehum_active=1)
        assert device_humidifier(d) is None
        dehum = device_dehumidifier(d)
        assert dehum is not None and dehum.val == 60

    def test_absent_blocks(self) -> None:
        d = _humidity_device(hum_active=None, dehum_active=None)
        assert device_humidifier(d) is None
        assert device_dehumidifier(d) is None

    def test_no_data(self) -> None:
        d = _device("563")
        assert device_humidifier(d) is None
        assert device_dehumidifier(d) is None
