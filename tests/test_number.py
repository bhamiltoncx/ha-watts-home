"""Unit tests for the humidity setpoint number entities."""

from __future__ import annotations

from collections.abc import Callable

from custom_components.watts_home.models import WattsDevice
from custom_components.watts_home.number import (
    HUMIDITY_SETPOINTS,
    WattsHumiditySetpointNumber,
    device_humidity_setpoints,
)


def _device(hum_active: int | None, dehum_active: int | None) -> WattsDevice:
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
            "name": "Living Room",
            "modelNumber": "563",
            "isConnected": True,
            "data": data,
        }
    )


class _RecordingClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str | float, ...]] = []

    async def set_humidity_setpoint(self, device_id: str, humidity: float) -> None:
        self.calls.append(("set_humidity_setpoint", device_id, humidity))

    async def set_dehumidity_setpoint(self, device_id: str, dehum: float) -> None:
        self.calls.append(("set_dehumidity_setpoint", device_id, dehum))

    async def refresh_device(self, device_id: str) -> None:
        self.calls.append(("refresh_device", device_id))


class _RecordingCoordinator:
    last_update_success = True

    def __init__(self, device: WattsDevice) -> None:
        self.data = {device.device_id: device}
        self.client = _RecordingClient()

    async def async_get_client(self) -> _RecordingClient:
        return self.client

    def optimistic_update(
        self, device_id: str, updater: Callable[[WattsDevice], None]
    ) -> None:
        updater(self.data[device_id])

    async def async_request_refresh(self) -> None:
        pass


def _entity(
    device: WattsDevice, key: str
) -> tuple[WattsHumiditySetpointNumber, _RecordingCoordinator]:
    coordinator = _RecordingCoordinator(device)
    description = next(d for d in HUMIDITY_SETPOINTS if d.key == key)
    entity = WattsHumiditySetpointNumber.__new__(WattsHumiditySetpointNumber)
    entity.coordinator = coordinator  # type: ignore[assignment]
    entity.entity_description = description
    entity._device_id = device.device_id
    return entity, coordinator


def _keys(device: WattsDevice) -> list[str]:
    return [d.key for d in device_humidity_setpoints(device)]


class TestWhichSetpointsExist:
    def test_humidifier_only(self) -> None:
        assert _keys(_device(hum_active=1, dehum_active=0)) == ["hum_setpoint"]

    def test_dehumidifier_only(self) -> None:
        assert _keys(_device(hum_active=0, dehum_active=1)) == ["dehum_setpoint"]

    def test_both(self) -> None:
        assert _keys(_device(hum_active=1, dehum_active=1)) == [
            "hum_setpoint",
            "dehum_setpoint",
        ]

    def test_neither_enabled(self) -> None:
        assert _keys(_device(hum_active=0, dehum_active=0)) == []

    def test_no_humidity_blocks(self) -> None:
        assert _keys(_device(hum_active=None, dehum_active=None)) == []

    def test_dehumidifier_unique_id_suffix_is_unchanged(self) -> None:
        keys = {d.key for d in HUMIDITY_SETPOINTS}
        assert "dehum_setpoint" in keys


class TestHumidifierSetpoint:
    def test_reads_value_and_range(self) -> None:
        entity, _ = _entity(_device(hum_active=1, dehum_active=0), "hum_setpoint")
        assert entity.available
        assert entity.native_value == 30
        assert entity.native_min_value == 10
        assert entity.native_max_value == 80
        assert entity.native_step == 1

    def test_unavailable_once_disabled(self) -> None:
        device = _device(hum_active=1, dehum_active=0)
        entity, _ = _entity(device, "hum_setpoint")
        assert device.data is not None and device.data.hum is not None
        device.data.hum.active = 0
        assert not entity.available
        assert entity.native_value is None

    async def test_writes_hum(self) -> None:
        device = _device(hum_active=1, dehum_active=0)
        entity, coordinator = _entity(device, "hum_setpoint")

        await entity.async_set_native_value(35.0)

        assert coordinator.client.calls == [
            ("set_humidity_setpoint", "d1", 35.0),
            ("refresh_device", "d1"),
        ]
        assert entity.native_value == 35.0


class TestDehumidifierSetpoint:
    async def test_writes_dehum(self) -> None:
        device = _device(hum_active=0, dehum_active=1)
        entity, coordinator = _entity(device, "dehum_setpoint")

        await entity.async_set_native_value(55.0)

        assert coordinator.client.calls == [
            ("set_dehumidity_setpoint", "d1", 55.0),
            ("refresh_device", "d1"),
        ]
        assert entity.native_value == 55.0
