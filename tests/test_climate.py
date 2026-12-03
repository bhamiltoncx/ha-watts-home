"""Unit tests for climate.py mapping helpers using real fixture data."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from homeassistant.components.climate import ClimateEntityFeature, HVACAction, HVACMode
from homeassistant.const import UnitOfTemperature
from homeassistant.helpers.temperature import display_temp

from custom_components.watts_home.models import WattsDevice

_ROOT = Path(__file__).parent.parent / "custom_components" / "watts_home"
_FIXTURE = Path(__file__).parent / "fixtures" / "devices.json"
_SETPOINT_FIXTURE = Path(__file__).parent / "fixtures" / "setpoint_devices.json"


def _load(name: str, path: Path) -> object:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


_const = _load("custom_components.watts_home.const", _ROOT / "const.py")
_climate = _load("custom_components.watts_home.climate", _ROOT / "climate.py")

device_hvac_modes = _climate.device_hvac_modes  # type: ignore[attr-defined]
device_hvac_mode = _climate.device_hvac_mode  # type: ignore[attr-defined]
device_hvac_action = _climate.device_hvac_action  # type: ignore[attr-defined]
device_current_temperature = _climate.device_current_temperature  # type: ignore[attr-defined]
device_current_humidity = _climate.device_current_humidity  # type: ignore[attr-defined]
device_target_humidity = _climate.device_target_humidity  # type: ignore[attr-defined]
device_target_temperature = _climate.device_target_temperature  # type: ignore[attr-defined]
device_target_temp_high = _climate.device_target_temp_high  # type: ignore[attr-defined]
device_target_temp_low = _climate.device_target_temp_low  # type: ignore[attr-defined]
device_temperature_unit = _climate.device_temperature_unit  # type: ignore[attr-defined]
device_supported_features = _climate.device_supported_features  # type: ignore[attr-defined]
device_schedule_active = _climate.device_schedule_active  # type: ignore[attr-defined]
device_min_temp = _climate.device_min_temp  # type: ignore[attr-defined]
device_max_temp = _climate.device_max_temp  # type: ignore[attr-defined]
device_target_temp_step = _climate.device_target_temp_step  # type: ignore[attr-defined]
WattsClimateEntity = _climate.WattsClimateEntity  # type: ignore[attr-defined]
WattsFloorClimateEntity = _climate.WattsFloorClimateEntity  # type: ignore[attr-defined]
device_floor_max_temp = _climate.device_floor_max_temp  # type: ignore[attr-defined]


@pytest.fixture(scope="module")
def devices() -> list[WattsDevice]:
    raw = json.loads(_FIXTURE.read_text())["body"]
    return [WattsDevice.model_validate(d) for d in raw]


def _by_model(devices: list[WattsDevice], model: str) -> WattsDevice:
    for d in devices:
        if d.model_number == model:
            return d
    raise KeyError(model)


def _by_name(devices: list[WattsDevice], name: str) -> WattsDevice:
    for d in devices:
        if d.name == name:
            return d
    raise KeyError(name)


# ---------------------------------------------------------------------------
# Model 561 — heat-only, no fan, Cool = null
# ---------------------------------------------------------------------------


class TestModel561:
    def test_hvac_modes(self, devices: list[WattsDevice]) -> None:
        d = _by_model(devices, "561")
        modes = device_hvac_modes(d)
        assert HVACMode.HEAT in modes
        assert HVACMode.OFF in modes
        assert HVACMode.COOL not in modes
        assert HVACMode.HEAT_COOL not in modes

    def test_hvac_mode(self, devices: list[WattsDevice]) -> None:
        d = _by_model(devices, "561")
        assert device_hvac_mode(d) == HVACMode.HEAT

    def test_hvac_action_heating(self, devices: list[WattsDevice]) -> None:
        d = _by_model(devices, "561")
        assert device_hvac_action(d) == HVACAction.HEATING

    def test_current_temperature(self, devices: list[WattsDevice]) -> None:
        d = _by_model(devices, "561")
        temp = device_current_temperature(d)
        assert temp is not None
        assert 40.0 <= temp <= 100.0

    def test_no_humidity(self, devices: list[WattsDevice]) -> None:
        d = _by_model(devices, "561")
        assert device_current_humidity(d) is None

    def test_target_temperature(self, devices: list[WattsDevice]) -> None:
        d = _by_model(devices, "561")
        temp = device_target_temperature(d)
        assert temp is not None

    def test_temperature_unit_fahrenheit(self, devices: list[WattsDevice]) -> None:
        d = _by_model(devices, "561")
        assert device_temperature_unit(d) == UnitOfTemperature.FAHRENHEIT

    def test_supported_features_no_fan_no_range(
        self, devices: list[WattsDevice]
    ) -> None:
        d = _by_model(devices, "561")
        feats = device_supported_features(d)
        assert feats & ClimateEntityFeature.TARGET_TEMPERATURE
        assert feats & ClimateEntityFeature.TURN_ON
        assert feats & ClimateEntityFeature.TURN_OFF
        assert not (feats & ClimateEntityFeature.FAN_MODE)
        assert not (feats & ClimateEntityFeature.TARGET_TEMPERATURE_RANGE)

    def test_schedule_inactive(self, devices: list[WattsDevice]) -> None:
        d = _by_model(devices, "561")
        assert device_schedule_active(d) is False


# ---------------------------------------------------------------------------
# Model 562 — heat/cool/auto, fan, Cool = 95 (sentinel)
# ---------------------------------------------------------------------------


class TestModel562:
    def test_hvac_modes_includes_auto(self, devices: list[WattsDevice]) -> None:
        d = _by_model(devices, "562")
        modes = device_hvac_modes(d)
        assert HVACMode.HEAT in modes
        assert HVACMode.COOL in modes
        assert HVACMode.HEAT_COOL in modes
        assert HVACMode.OFF in modes

    def test_supported_features_has_fan_and_range(
        self, devices: list[WattsDevice]
    ) -> None:
        d = _by_model(devices, "562")
        feats = device_supported_features(d)
        assert feats & ClimateEntityFeature.FAN_MODE
        assert feats & ClimateEntityFeature.TARGET_TEMPERATURE_RANGE

    def test_target_temp_high_cool_sentinel(self, devices: list[WattsDevice]) -> None:
        d = _by_model(devices, "562")
        # API returns 95 as "not configured" — we expose it as-is
        high = device_target_temp_high(d)
        assert high == 95.0

    def test_target_temp_low_heat(self, devices: list[WattsDevice]) -> None:
        d = _by_model(devices, "562")
        low = device_target_temp_low(d)
        assert low is not None

    def test_hvac_action_off_or_idle(self, devices: list[WattsDevice]) -> None:
        d = _by_model(devices, "562")
        action = device_hvac_action(d)
        assert action in (
            HVACAction.OFF,
            HVACAction.IDLE,
            HVACAction.HEATING,
            HVACAction.COOLING,
        )


# ---------------------------------------------------------------------------
# Model names
# ---------------------------------------------------------------------------


class TestModelNames:
    def test_561_model_name(self, devices: list[WattsDevice]) -> None:
        from custom_components.watts_home.const import MODEL_NAMES  # type: ignore[import]

        assert MODEL_NAMES["561"] == "Tekmar WiFi Thermostat 561"

    def test_562_model_name(self, devices: list[WattsDevice]) -> None:
        from custom_components.watts_home.const import MODEL_NAMES  # type: ignore[import]

        assert MODEL_NAMES["562"] == "Tekmar WiFi Thermostat 562"

    def test_170_model_name(self, devices: list[WattsDevice]) -> None:
        from custom_components.watts_home.const import MODEL_NAMES  # type: ignore[import]

        assert MODEL_NAMES["170"] == "Tekmar Wi-Fi Setpoint Control 170"


# ---------------------------------------------------------------------------
# Model 563
# ---------------------------------------------------------------------------


class TestModel563:
    def test_hvac_modes_includes_auto(self, devices: list[WattsDevice]) -> None:
        d = _by_model(devices, "563")
        modes = device_hvac_modes(d)
        assert HVACMode.HEAT_COOL in modes

    def test_supported_features_has_fan(self, devices: list[WattsDevice]) -> None:
        d = _by_model(devices, "563")
        feats = device_supported_features(d)
        assert feats & ClimateEntityFeature.FAN_MODE


class TestEmergencyHeat:
    """Emer mode is not a valid HVACMode — it should be filtered from modes
    but not crash device_hvac_mode() when the device is in Emer."""

    def test_emer_filtered_from_modes_list(self) -> None:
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
                        "Val": "Heat",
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
        modes = device_hvac_modes(d)
        # "Emer" maps to "emergency_heat" which has no HVACMode → filtered out
        for m in modes:
            assert isinstance(m, HVACMode)

    def test_device_in_emer_mode_falls_back_to_heat(self) -> None:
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
        mode = device_hvac_mode(d)
        assert mode == HVACMode.HEAT


# ---------------------------------------------------------------------------
# Null-data robustness
# ---------------------------------------------------------------------------

_NULL_DEVICE: WattsDevice = WattsDevice.model_validate(
    {
        "deviceId": "null-test",
        "name": "Null Device",
        "modelNumber": "561",
        "isConnected": False,
        "data": {
            "Mode": None,
            "State": None,
            "Sensors": None,
            "Target": None,
            "TempUnits": None,
            "SchedEnable": None,
        },
    }
)

_NULL_DATA_FIELD_DEVICE: WattsDevice = WattsDevice.model_validate(
    {
        "deviceId": "null-data-field-test",
        "name": "Null Data Field Device",
        "modelNumber": "561",
        "isConnected": False,
        "data": None,
    }
)


class TestNullDataField:
    """Guards against device.data itself being None."""

    def test_hvac_modes_returns_off(self) -> None:
        assert device_hvac_modes(_NULL_DATA_FIELD_DEVICE) == [HVACMode.OFF]

    def test_hvac_mode_returns_off(self) -> None:
        assert device_hvac_mode(_NULL_DATA_FIELD_DEVICE) == HVACMode.OFF

    def test_hvac_action_returns_none(self) -> None:
        assert device_hvac_action(_NULL_DATA_FIELD_DEVICE) is None

    def test_current_temperature_returns_none(self) -> None:
        assert device_current_temperature(_NULL_DATA_FIELD_DEVICE) is None

    def test_current_humidity_returns_none(self) -> None:
        assert device_current_humidity(_NULL_DATA_FIELD_DEVICE) is None

    def test_target_temperature_returns_none(self) -> None:
        assert device_target_temperature(_NULL_DATA_FIELD_DEVICE) is None

    def test_target_temp_high_returns_none(self) -> None:
        assert device_target_temp_high(_NULL_DATA_FIELD_DEVICE) is None

    def test_target_temp_low_returns_none(self) -> None:
        assert device_target_temp_low(_NULL_DATA_FIELD_DEVICE) is None

    def test_temperature_unit_returns_celsius(self) -> None:
        assert (
            device_temperature_unit(_NULL_DATA_FIELD_DEVICE)
            == UnitOfTemperature.CELSIUS
        )

    def test_supported_features_does_not_raise(self) -> None:
        feats = device_supported_features(_NULL_DATA_FIELD_DEVICE)
        assert feats & ClimateEntityFeature.TURN_ON
        assert feats & ClimateEntityFeature.TURN_OFF

    def test_schedule_active_returns_false(self) -> None:
        assert device_schedule_active(_NULL_DATA_FIELD_DEVICE) is False


class TestNullData:
    def test_hvac_modes_returns_off(self) -> None:
        assert device_hvac_modes(_NULL_DEVICE) == [HVACMode.OFF]

    def test_hvac_mode_returns_off(self) -> None:
        assert device_hvac_mode(_NULL_DEVICE) == HVACMode.OFF

    def test_hvac_action_returns_none(self) -> None:
        assert device_hvac_action(_NULL_DEVICE) is None

    def test_current_temperature_returns_none(self) -> None:
        assert device_current_temperature(_NULL_DEVICE) is None

    def test_current_humidity_returns_none(self) -> None:
        assert device_current_humidity(_NULL_DEVICE) is None

    def test_target_temperature_returns_none(self) -> None:
        assert device_target_temperature(_NULL_DEVICE) is None

    def test_target_temp_high_returns_none(self) -> None:
        assert device_target_temp_high(_NULL_DEVICE) is None

    def test_target_temp_low_returns_none(self) -> None:
        assert device_target_temp_low(_NULL_DEVICE) is None

    def test_temperature_unit_returns_celsius_default(self) -> None:
        assert device_temperature_unit(_NULL_DEVICE) == UnitOfTemperature.CELSIUS

    def test_supported_features_does_not_raise(self) -> None:
        feats = device_supported_features(_NULL_DEVICE)
        assert feats & ClimateEntityFeature.TURN_ON
        assert feats & ClimateEntityFeature.TURN_OFF

    def test_schedule_active_returns_false(self) -> None:
        assert device_schedule_active(_NULL_DEVICE) is False


# ---------------------------------------------------------------------------
# Setpoint bounds — Target present but without Min/Max/Steps (issue #14)
# ---------------------------------------------------------------------------


def _bounds_device(
    *,
    target: dict[str, float] | None = None,
    schedule: dict[str, float] | None = None,
    mode: str = "Heat",
    units: str = "F",
) -> WattsDevice:
    data: dict[str, object] = {
        "Mode": {"Val": mode, "Enum": ["Off", "Heat", "Cool", "Auto"]},
        "TempUnits": {"Val": units},
    }
    if target is not None:
        data["Target"] = target
    if schedule is not None:
        data["Schedule"] = schedule
    return WattsDevice.model_validate(
        {
            "deviceId": "bounds-1",
            "name": "Bounds",
            "modelNumber": "170",
            "isConnected": True,
            "data": data,
        }
    )


class TestSetpointBounds:
    """A Tekmar 170 returns Target without Min/Max/Steps (issue #14)."""

    def test_target_range_is_used_when_present(self) -> None:
        d = _bounds_device(
            target={"Heat": 68.0, "Min": 40.0, "Max": 95.0, "Steps": 1.0}
        )
        assert device_min_temp(d) == 40.0
        assert device_max_temp(d) == 95.0
        assert device_target_temp_step(d, UnitOfTemperature.FAHRENHEIT) == 1.0

    def test_heat_mode_falls_back_to_schedule_heat_range(self) -> None:
        d = _bounds_device(
            target={"Heat": 68.0},
            schedule={"HeatMin": 50.0, "HeatMax": 90.0},
        )
        assert device_min_temp(d) == 50.0
        assert device_max_temp(d) == 90.0

    def test_cool_mode_falls_back_to_schedule_cool_range(self) -> None:
        d = _bounds_device(
            target={"Cool": 74.0},
            schedule={"CoolMin": 60.0, "CoolMax": 99.0},
            mode="Cool",
        )
        assert device_min_temp(d) == 60.0
        assert device_max_temp(d) == 99.0

    def test_heat_cool_mode_spans_both_schedule_ranges(self) -> None:
        d = _bounds_device(
            target={"Heat": 68.0, "Cool": 74.0},
            schedule={
                "HeatMin": 50.0,
                "HeatMax": 90.0,
                "CoolMin": 60.0,
                "CoolMax": 99.0,
            },
            mode="Auto",
        )
        assert device_min_temp(d) == 50.0
        assert device_max_temp(d) == 99.0

    def test_fahrenheit_device_without_schedule_uses_converted_ha_defaults(
        self,
    ) -> None:
        d = _bounds_device(target={"Heat": 68.0})
        assert device_min_temp(d) == pytest.approx(44.6)
        assert device_max_temp(d) == pytest.approx(95.0)

    def test_celsius_device_without_schedule_uses_ha_defaults(self) -> None:
        d = _bounds_device(target={"Heat": 20.0}, units="C")
        assert device_min_temp(d) == pytest.approx(7.0)
        assert device_max_temp(d) == pytest.approx(35.0)

    def test_schedule_without_bounds_uses_ha_defaults(self) -> None:
        d = _bounds_device(target={"Heat": 68.0}, schedule={"SchedActive": 1})
        assert device_min_temp(d) == pytest.approx(44.6)
        assert device_max_temp(d) == pytest.approx(95.0)

    def test_step_falls_back_to_one_when_absent(self) -> None:
        d = _bounds_device(target={"Heat": 68.0})
        assert device_target_temp_step(d, UnitOfTemperature.FAHRENHEIT) == 1.0

    def test_null_data_still_yields_numeric_bounds(self) -> None:
        assert isinstance(device_min_temp(_NULL_DATA_FIELD_DEVICE), float)
        assert isinstance(device_max_temp(_NULL_DATA_FIELD_DEVICE), float)
        assert isinstance(
            device_target_temp_step(
                _NULL_DATA_FIELD_DEVICE, UnitOfTemperature.FAHRENHEIT
            ),
            float,
        )

    def test_null_target_still_yields_numeric_bounds(self) -> None:
        assert isinstance(device_min_temp(_NULL_DEVICE), float)
        assert isinstance(device_max_temp(_NULL_DEVICE), float)
        assert isinstance(
            device_target_temp_step(_NULL_DEVICE, UnitOfTemperature.FAHRENHEIT), float
        )


class TestEntitySetpointBounds:
    """HA core compares `check_temp < entity.min_temp`, so None is a TypeError."""

    @staticmethod
    def _stub(device: WattsDevice) -> SimpleNamespace:
        return SimpleNamespace(
            _device=lambda: device,
            hass=_hass_using(UnitOfTemperature.FAHRENHEIT),
        )

    def test_min_temp_is_never_none_without_target_range(self) -> None:
        stub = self._stub(_bounds_device(target={"Heat": 68.0}))
        assert isinstance(WattsClimateEntity.min_temp.fget(stub), float)

    def test_max_temp_is_never_none_without_target_range(self) -> None:
        stub = self._stub(_bounds_device(target={"Heat": 68.0}))
        assert isinstance(WattsClimateEntity.max_temp.fget(stub), float)

    def test_target_temperature_step_is_never_none_without_target_range(self) -> None:
        stub = self._stub(_bounds_device(target={"Heat": 68.0}))
        assert isinstance(WattsClimateEntity.target_temperature_step.fget(stub), float)


class TestSetpointLimitFields:
    """Setpoint controls (Tekmar 170) carry their range in Heat/CoolMin|MaxLimit."""

    def test_heat_limit_fields_used_when_min_max_absent(self) -> None:
        d = _bounds_device(
            target={
                "Heat": 104.0,
                "Cool": None,
                "HeatMinLimit": 40.0,
                "HeatMaxLimit": 230.0,
                "CoolMinLimit": None,
                "CoolMaxLimit": None,
                "Steps": 1.0,
            }
        )
        assert device_min_temp(d) == 40.0
        assert device_max_temp(d) == 230.0

    def test_cool_mode_uses_cool_limit_fields(self) -> None:
        d = _bounds_device(
            target={"Cool": 74.0, "CoolMinLimit": 50.0, "CoolMaxLimit": 99.0},
            mode="Cool",
        )
        assert device_min_temp(d) == 50.0
        assert device_max_temp(d) == 99.0

    def test_heat_cool_mode_spans_both_limit_fields(self) -> None:
        d = _bounds_device(
            target={
                "Heat": 68.0,
                "Cool": 74.0,
                "HeatMinLimit": 40.0,
                "HeatMaxLimit": 90.0,
                "CoolMinLimit": 50.0,
                "CoolMaxLimit": 99.0,
            },
            mode="Auto",
        )
        assert device_min_temp(d) == 40.0
        assert device_max_temp(d) == 99.0

    def test_target_min_max_take_precedence_over_limits(self) -> None:
        d = _bounds_device(
            target={
                "Heat": 68.0,
                "Min": 45.0,
                "Max": 90.0,
                "HeatMinLimit": 40.0,
                "HeatMaxLimit": 230.0,
            }
        )
        assert device_min_temp(d) == 45.0
        assert device_max_temp(d) == 90.0

    def test_null_limits_fall_back_to_ha_defaults(self) -> None:
        d = _bounds_device(
            target={"Cool": 74.0, "CoolMinLimit": None, "CoolMaxLimit": None},
            mode="Cool",
        )
        assert device_min_temp(d) == pytest.approx(44.6)
        assert device_max_temp(d) == pytest.approx(95.0)

    def test_limits_win_over_schedule_bounds(self) -> None:
        d = _bounds_device(
            target={"Heat": 104.0, "HeatMinLimit": 40.0, "HeatMaxLimit": 230.0},
            schedule={"HeatMin": 50.0, "HeatMax": 90.0},
        )
        assert device_min_temp(d) == 40.0
        assert device_max_temp(d) == 230.0


# ---------------------------------------------------------------------------
# Floor setpoint bounds — Schedule without FloorMax
# ---------------------------------------------------------------------------


def _floor_device(
    *,
    schedule: dict[str, object] | None = None,
    units: str = "F",
) -> WattsDevice:
    data: dict[str, object] = {
        "Mode": {"Val": "Heat", "Enum": ["Off", "Heat"]},
        "TempUnits": {"Val": units},
        "Sensors": {"Floor": {"Val": 72.0, "Status": "Okay"}},
    }
    if schedule is not None:
        data["Schedule"] = schedule
    return WattsDevice.model_validate(
        {
            "deviceId": "floor-1",
            "name": "Slab",
            "modelNumber": "563",
            "isConnected": True,
            "data": data,
        }
    )


class TestFloorMaxTemp:
    """FloorMax governs the floor entity's upper bound; 0 would reject every setpoint."""

    def test_schedule_floor_max_is_used_when_present(self) -> None:
        d = _floor_device(schedule={"Floor": {"W": 70.0, "A": 0.0}, "FloorMax": 85.0})
        assert device_floor_max_temp(d) == 85.0

    def test_falls_back_when_floor_max_absent(self) -> None:
        d = _floor_device(schedule={"Floor": {"W": 70.0, "A": 0.0}})
        assert device_floor_max_temp(d) == pytest.approx(95.0)

    def test_falls_back_when_floor_max_is_zero(self) -> None:
        d = _floor_device(schedule={"Floor": {"W": 70.0, "A": 0.0}, "FloorMax": 0})
        assert device_floor_max_temp(d) == pytest.approx(95.0)

    def test_celsius_device_falls_back_to_celsius_default(self) -> None:
        d = _floor_device(schedule={"Floor": {"W": 21.0, "A": 0.0}}, units="C")
        assert device_floor_max_temp(d) == pytest.approx(35.0)

    def test_falls_back_when_schedule_absent(self) -> None:
        assert device_floor_max_temp(_floor_device()) == pytest.approx(95.0)

    def test_null_data_still_yields_numeric_bound(self) -> None:
        assert isinstance(device_floor_max_temp(_NULL_DATA_FIELD_DEVICE), float)


class TestFloorEntityMaxTemp:
    """A 0 upper bound makes HA core reject every floor setpoint as out of range."""

    @staticmethod
    def _stub(device: WattsDevice) -> SimpleNamespace:
        return SimpleNamespace(_device=lambda: device)

    def test_max_temp_exceeds_min_temp_without_floor_max(self) -> None:
        stub = self._stub(_floor_device(schedule={"Floor": {"W": 70.0, "A": 0.0}}))
        assert WattsFloorClimateEntity.max_temp.fget(
            stub
        ) > WattsFloorClimateEntity.min_temp.fget(stub)

    def test_max_temp_uses_schedule_floor_max(self) -> None:
        d = _floor_device(schedule={"Floor": {"W": 70.0, "A": 0.0}, "FloorMax": 85.0})
        assert WattsFloorClimateEntity.max_temp.fget(self._stub(d)) == 85.0


# ---------------------------------------------------------------------------
# Current temperature follows Target.Sensor (setpoint controls use Sensor1)
# ---------------------------------------------------------------------------


def _sensor_device(
    *,
    sensors: dict[str, object],
    target: dict[str, object] | None = None,
) -> WattsDevice:
    data: dict[str, object] = {
        "Mode": {"Val": "Heat", "Enum": ["Off", "Heat"]},
        "TempUnits": {"Val": "F"},
        "Sensors": sensors,
    }
    if target is not None:
        data["Target"] = target
    return WattsDevice.model_validate(
        {
            "deviceId": "sensor-1",
            "name": "Tank",
            "modelNumber": "170",
            "isConnected": True,
            "data": data,
        }
    )


class TestCurrentTemperatureSensorSelection:
    """A 170 reports its controlled medium under Sensors.Sensor1, not Room."""

    def test_uses_the_sensor_named_by_target(self) -> None:
        d = _sensor_device(
            sensors={"Sensor1": {"Val": 103.0, "Status": "Okay"}},
            target={"Sensor": "Sensor1", "Heat": 104.0},
        )
        assert device_current_temperature(d) == 103.0

    def test_ignores_named_sensor_that_is_not_okay(self) -> None:
        d = _sensor_device(
            sensors={"Sensor1": {"Val": 103.0, "Status": "Absent"}},
            target={"Sensor": "Sensor1", "Heat": 104.0},
        )
        assert device_current_temperature(d) is None

    def test_named_room_sensor_still_resolves(self) -> None:
        d = _sensor_device(
            sensors={"Room": {"Val": 68.0, "Status": "Okay"}},
            target={"Sensor": "Room", "Heat": 70.0},
        )
        assert device_current_temperature(d) == 68.0

    def test_falls_back_to_room_without_a_named_sensor(self) -> None:
        d = _sensor_device(
            sensors={"Room": {"Val": 68.0, "Status": "Okay"}},
            target={"Heat": 70.0},
        )
        assert device_current_temperature(d) == 68.0

    def test_falls_back_to_room_when_named_sensor_is_missing(self) -> None:
        d = _sensor_device(
            sensors={"Room": {"Val": 68.0, "Status": "Okay"}},
            target={"Sensor": "Sensor3", "Heat": 70.0},
        )
        assert device_current_temperature(d) == 68.0

    def test_returns_none_when_no_sensor_resolves(self) -> None:
        d = _sensor_device(
            sensors={"Sensor1": {"Val": 103.0, "Status": "Okay"}},
            target={"Sensor": "Sensor2", "Heat": 104.0},
        )
        assert device_current_temperature(d) is None


# ---------------------------------------------------------------------------
# Setpoint Control 170 — the whole surface, from a real payload (issue #14)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def setpoint_device() -> WattsDevice:
    raw = json.loads(_SETPOINT_FIXTURE.read_text())["body"]
    return WattsDevice.model_validate(raw[0])


class TestSetpointControl170:
    def test_bounds_come_from_the_limit_fields(
        self, setpoint_device: WattsDevice
    ) -> None:
        assert device_min_temp(setpoint_device) == 40.0
        assert device_max_temp(setpoint_device) == 230.0

    def test_current_temperature_reads_sensor1(
        self, setpoint_device: WattsDevice
    ) -> None:
        assert device_current_temperature(setpoint_device) == 103.0

    def test_target_temperature_is_the_heat_setpoint(
        self, setpoint_device: WattsDevice
    ) -> None:
        assert device_target_temperature(setpoint_device) == 104.0

    def test_heat_only_modes(self, setpoint_device: WattsDevice) -> None:
        assert device_hvac_modes(setpoint_device) == [HVACMode.OFF, HVACMode.HEAT]

    def test_step_is_one_degree(self, setpoint_device: WattsDevice) -> None:
        assert (
            device_target_temp_step(setpoint_device, UnitOfTemperature.FAHRENHEIT)
            == 1.0
        )

    def test_the_held_setpoint_is_settable(self, setpoint_device: WattsDevice) -> None:
        """HA core rejects a setpoint outside [min_temp, max_temp]."""
        target = device_target_temperature(setpoint_device)
        assert target is not None
        assert device_min_temp(setpoint_device) <= target
        assert target <= device_max_temp(setpoint_device)


# ---------------------------------------------------------------------------
# Display precision — a Celsius-configured device reports half-degree steps
# ---------------------------------------------------------------------------


def _celsius_device(*, room: float, heat: float = 21.0) -> WattsDevice:
    """A device set to Celsius, which the API reports in 0.5° steps."""
    return WattsDevice.model_validate(
        {
            "deviceId": "celsius-1",
            "name": "Office",
            "modelNumber": "561",
            "isConnected": True,
            "data": {
                "Mode": {"Val": "Heat", "Enum": ["Off", "Heat"]},
                "TempUnits": {"Val": "C"},
                "Sensors": {"Room": {"Val": room, "Status": "Okay"}},
                "Target": {"Sensor": "Room", "Heat": heat, "Steps": 0.5},
            },
        }
    )


def _hass_using(unit: str) -> SimpleNamespace:
    return SimpleNamespace(
        config=SimpleNamespace(units=SimpleNamespace(temperature_unit=unit))
    )


class TestDisplayPrecision:
    """HA core rounds current_temperature to `precision` before publishing it.

    Its default is whole degrees whenever the *system* unit is Fahrenheit, which
    silently discards the half-degrees a Celsius-configured device reports.
    """

    @staticmethod
    def _entity(cls: type, device: WattsDevice) -> object:
        entity = cls.__new__(cls)
        entity._device = lambda: device  # type: ignore[attr-defined]
        return entity

    def test_half_degree_reading_survives_on_a_fahrenheit_install(self) -> None:
        entity = self._entity(WattsClimateEntity, _celsius_device(room=22.5))
        shown = display_temp(
            _hass_using(UnitOfTemperature.FAHRENHEIT),
            entity.native_current_temperature,  # type: ignore[attr-defined]
            entity.native_temperature_unit,  # type: ignore[attr-defined]
            entity.precision,  # type: ignore[attr-defined]
        )
        assert shown == pytest.approx(72.5)

    def test_floor_entity_keeps_half_degrees_too(self) -> None:
        d = _floor_device(
            schedule={"Floor": {"W": 21.0, "A": 0.0}, "FloorMax": 29.0}, units="C"
        )
        entity = self._entity(WattsFloorClimateEntity, d)
        shown = display_temp(
            _hass_using(UnitOfTemperature.FAHRENHEIT),
            entity.native_current_temperature,  # type: ignore[attr-defined]
            entity.native_temperature_unit,  # type: ignore[attr-defined]
            entity.precision,  # type: ignore[attr-defined]
        )
        assert shown == pytest.approx(161.6)

    def test_whole_degree_fahrenheit_reading_is_unchanged(self) -> None:
        """The common case must not gain spurious decimals."""
        entity = self._entity(
            WattsClimateEntity,
            _sensor_device(
                sensors={"Room": {"Val": 74.0, "Status": "Okay"}},
                target={"Sensor": "Room", "Heat": 70.0},
            ),
        )
        shown = display_temp(
            _hass_using(UnitOfTemperature.FAHRENHEIT),
            entity.native_current_temperature,  # type: ignore[attr-defined]
            entity.native_temperature_unit,  # type: ignore[attr-defined]
            entity.precision,  # type: ignore[attr-defined]
        )
        assert shown == 74.0


# ---------------------------------------------------------------------------
# Setpoint step must be expressed in the unit HA displays
# ---------------------------------------------------------------------------


class TestTargetTempStepUnits:
    """HA core publishes target_temperature_step unconverted.

    Unlike min_temp/max_temp, which it passes through show_temp, the step is
    copied straight into the state and read in the *system* unit. A Celsius
    device's 0.5 step would otherwise be offered as 0.5 °F — a setpoint the
    thermostat cannot hold.
    """

    def test_celsius_half_step_is_nine_tenths_of_a_fahrenheit_degree(self) -> None:
        d = _celsius_device(room=22.5)
        assert device_target_temp_step(
            d, UnitOfTemperature.FAHRENHEIT
        ) == pytest.approx(0.9)

    def test_conversion_avoids_deprecated_helpers(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        d = _celsius_device(room=22.5)
        device_target_temp_step(d, UnitOfTemperature.FAHRENHEIT)
        assert "deprecated" not in caplog.text

    def test_step_is_untouched_when_the_units_already_match(self) -> None:
        d = _celsius_device(room=22.5)
        assert device_target_temp_step(d, UnitOfTemperature.CELSIUS) == pytest.approx(
            0.5
        )

    def test_fahrenheit_device_on_a_fahrenheit_system_is_unchanged(self) -> None:
        d = _bounds_device(target={"Heat": 68.0, "Steps": 1.0})
        assert device_target_temp_step(
            d, UnitOfTemperature.FAHRENHEIT
        ) == pytest.approx(1.0)

    def test_missing_step_falls_back_to_one_device_degree(self) -> None:
        """The fallback is 1° in the device's unit, so it converts too."""
        d = _bounds_device(target={"Heat": 21.0}, units="C")
        assert device_target_temp_step(
            d, UnitOfTemperature.FAHRENHEIT
        ) == pytest.approx(1.8)

    def test_entity_converts_to_the_system_unit(self) -> None:
        entity = WattsClimateEntity.__new__(WattsClimateEntity)
        entity._device = lambda: _celsius_device(room=22.5)  # type: ignore[attr-defined]
        entity.hass = _hass_using(UnitOfTemperature.FAHRENHEIT)  # type: ignore[attr-defined]
        assert entity.target_temperature_step == pytest.approx(0.9)  # type: ignore[attr-defined]

    def test_floor_entity_converts_its_step_too(self) -> None:
        entity = WattsFloorClimateEntity.__new__(WattsFloorClimateEntity)
        entity._device = lambda: _floor_device(units="C")  # type: ignore[attr-defined]
        entity.hass = _hass_using(UnitOfTemperature.FAHRENHEIT)  # type: ignore[attr-defined]
        assert entity.target_temperature_step == pytest.approx(1.8)  # type: ignore[attr-defined]


class TestLegacyTemperatureNames:
    """HA before 2026.11 reads the pre-native names, so they must stay aliased."""

    @pytest.mark.parametrize(
        ("cls", "names"),
        [
            (
                WattsClimateEntity,
                [
                    "current_temperature",
                    "target_temperature",
                    "target_temperature_high",
                    "target_temperature_low",
                    "temperature_unit",
                ],
            ),
            (
                WattsFloorClimateEntity,
                ["current_temperature", "target_temperature", "temperature_unit"],
            ),
        ],
    )
    def test_legacy_name_aliases_native_property(
        self, cls: type, names: list[str]
    ) -> None:
        for name in names:
            assert vars(cls)[name] is vars(cls)[f"native_{name}"]


class _RecordingClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str | float, ...]] = []

    async def set_humidity_setpoint(self, device_id: str, humidity: float) -> None:
        self.calls.append(("set_humidity_setpoint", device_id, humidity))

    async def refresh_device(self, device_id: str) -> None:
        self.calls.append(("refresh_device", device_id))


class _RecordingCoordinator:
    def __init__(self, device: WattsDevice) -> None:
        self.data = {device.device_id: device}
        self.client = _RecordingClient()
        self.refreshes = 0

    async def async_get_client(self) -> _RecordingClient:
        return self.client

    def optimistic_update(self, device_id: str, updater: object) -> None:
        updater(self.data[device_id])  # type: ignore[operator]

    async def async_request_refresh(self) -> None:
        self.refreshes += 1


class TestSetHumidity:
    """The thermostat entity advertises TARGET_HUMIDITY, so it must handle it."""

    @staticmethod
    def _entity(device: WattsDevice) -> tuple[object, _RecordingCoordinator]:
        coordinator = _RecordingCoordinator(device)
        entity = WattsClimateEntity.__new__(WattsClimateEntity)
        entity.coordinator = coordinator  # type: ignore[attr-defined]
        entity._device_id = device.device_id  # type: ignore[attr-defined]
        return entity, coordinator

    async def test_writes_the_humidifier_setpoint(
        self, devices: list[WattsDevice]
    ) -> None:
        device = _by_name(devices, "Radiant Room").model_copy(deep=True)
        entity, coordinator = self._entity(device)

        await entity.async_set_humidity(35)  # type: ignore[attr-defined]

        assert coordinator.client.calls == [
            ("set_humidity_setpoint", device.device_id, 35.0),
            ("refresh_device", device.device_id),
        ]
        assert coordinator.refreshes == 1

    async def test_shows_the_new_setpoint_before_the_refresh(
        self, devices: list[WattsDevice]
    ) -> None:
        device = _by_name(devices, "Radiant Room").model_copy(deep=True)
        entity, _ = self._entity(device)

        await entity.async_set_humidity(35)  # type: ignore[attr-defined]

        assert device_target_humidity(device) == 35.0
