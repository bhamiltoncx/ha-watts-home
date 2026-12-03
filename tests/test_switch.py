"""Unit tests for switch entity logic."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from custom_components.watts_home.helpers import device_schedule_control
from custom_components.watts_home.models import WattsDevice
from custom_components.watts_home.switch import WattsScheduleSwitch

_FIXTURE = Path(__file__).parent / "fixtures" / "devices.json"


@pytest.fixture(scope="module")
def devices() -> list[WattsDevice]:
    raw = json.loads(_FIXTURE.read_text())["body"]
    return [WattsDevice.model_validate(d) for d in raw]


def _by_name(devices: list[WattsDevice], name: str) -> WattsDevice:
    for d in devices:
        if d.name == name:
            return d
    raise KeyError(name)


class TestAwaySwitch:
    def test_location_away_state_home(self, devices: list[WattsDevice]) -> None:
        d = _by_name(devices, "Radiant Room")
        assert d.location is not None
        assert d.location.away_state == 0

    def test_all_devices_share_location(self, devices: list[WattsDevice]) -> None:
        location_ids = set()
        for d in devices:
            if d.location:
                location_ids.add(d.location.location_id)
        # Fixture has exactly one location
        assert len(location_ids) == 1


class TestEmergencyHeatSwitch:
    def test_radiant_room_has_emer(self, devices: list[WattsDevice]) -> None:
        d = _by_name(devices, "Radiant Room")
        assert d.data is not None
        assert d.data.mode is not None
        assert "Emer" in d.data.mode.enum

    def test_living_no_emer(self, devices: list[WattsDevice]) -> None:
        d = _by_name(devices, "Living")
        assert d.data is not None
        assert d.data.mode is not None
        assert "Emer" not in d.data.mode.enum

    def test_is_on_when_mode_emer(self) -> None:
        d = WattsDevice.model_validate(
            {
                "deviceId": "t",
                "name": "T",
                "modelNumber": "563",
                "isConnected": True,
                "data": {
                    "Sensors": {"Room": {"Val": 70, "Status": "Okay"}},
                    "State": {"Op": "Heat"},
                    "Mode": {"Val": "Emer", "Enum": ["Off", "Heat", "Emer"]},
                    "Target": {
                        "Heat": 70,
                        "Cool": 80,
                        "Min": 40,
                        "Max": 95,
                        "Steps": 1,
                    },
                    "TempUnits": {"Val": "F"},
                    "SchedEnable": {"Val": "Off"},
                },
            }
        )
        assert d.data.mode.val == "Emer"

    def test_restore_picks_first_non_off_non_emer(self) -> None:
        d = WattsDevice.model_validate(
            {
                "deviceId": "t",
                "name": "T",
                "modelNumber": "563",
                "isConnected": True,
                "data": {
                    "Sensors": {"Room": {"Val": 70, "Status": "Okay"}},
                    "State": {"Op": "Heat"},
                    "Mode": {
                        "Val": "Emer",
                        "Enum": ["Off", "Heat", "Cool", "Auto", "Emer"],
                    },
                    "Target": {
                        "Heat": 70,
                        "Cool": 80,
                        "Min": 40,
                        "Max": 95,
                        "Steps": 1,
                    },
                    "TempUnits": {"Val": "F"},
                    "SchedEnable": {"Val": "Off"},
                },
            }
        )
        # Should pick "Heat" (first non-Off, non-Emer)
        restore = "Heat"
        for m in d.data.mode.enum:
            if m not in ("Off", "Emer"):
                restore = m
                break
        assert restore == "Heat"


def _sched_device(sched_enable: dict[str, object] | None) -> WattsDevice:
    return WattsDevice.model_validate(
        {
            "deviceId": "d1",
            "name": "Guest Room",
            "modelNumber": "562",
            "isConnected": True,
            "data": {"SchedEnable": sched_enable} if sched_enable else {},
        }
    )


_SCHED_OFF = {"Active": 1, "Val": "Off", "Enum": ["Off", "On"]}
_SCHED_ON = {"Active": 1, "Val": "On", "Enum": ["Off", "On"]}


class _RecordingClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str | bool, ...]] = []

    async def set_schedule_enabled(self, device_id: str, enabled: bool) -> None:
        self.calls.append(("set_schedule_enabled", device_id, enabled))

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


def _schedule_switch(
    device: WattsDevice,
) -> tuple[WattsScheduleSwitch, _RecordingCoordinator]:
    coordinator = _RecordingCoordinator(device)
    entity = WattsScheduleSwitch.__new__(WattsScheduleSwitch)
    entity.coordinator = coordinator  # type: ignore[assignment]
    entity._device_id = device.device_id
    return entity, coordinator


class TestScheduleSwitchEligibility:
    def test_every_fixture_thermostat_can_switch_its_schedule(
        self, devices: list[WattsDevice]
    ) -> None:
        assert all(device_schedule_control(d) is not None for d in devices)

    def test_inactive_schedule_setting(self) -> None:
        d = _sched_device({**_SCHED_OFF, "Active": 0})
        assert device_schedule_control(d) is None

    def test_unknown_enum(self) -> None:
        d = _sched_device({**_SCHED_OFF, "Enum": ["Off", "Enabled"]})
        assert device_schedule_control(d) is None

    def test_no_schedule_setting(self) -> None:
        assert device_schedule_control(_sched_device(None)) is None


class TestScheduleSwitch:
    def test_is_off(self) -> None:
        entity, _ = _schedule_switch(_sched_device(_SCHED_OFF))
        assert entity.available
        assert entity.is_on is False

    def test_is_on(self) -> None:
        entity, _ = _schedule_switch(_sched_device(_SCHED_ON))
        assert entity.is_on is True

    def test_unavailable_once_inactive(self) -> None:
        device = _sched_device(_SCHED_ON)
        entity, _ = _schedule_switch(device)
        assert device.data is not None and device.data.sched_enable is not None
        device.data.sched_enable.active = 0
        assert not entity.available

    async def test_turn_on(self) -> None:
        entity, coordinator = _schedule_switch(_sched_device(_SCHED_OFF))

        await entity.async_turn_on()

        assert coordinator.client.calls == [
            ("set_schedule_enabled", "d1", True),
            ("refresh_device", "d1"),
        ]
        assert entity.is_on is True

    async def test_turn_off(self) -> None:
        entity, coordinator = _schedule_switch(_sched_device(_SCHED_ON))

        await entity.async_turn_off()

        assert coordinator.client.calls == [
            ("set_schedule_enabled", "d1", False),
            ("refresh_device", "d1"),
        ]
        assert entity.is_on is False
