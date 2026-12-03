"""Climate platform for the Watts Home (Tekmar) integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ATTR_TARGET_TEMP_HIGH,
    ATTR_TARGET_TEMP_LOW,
    DEFAULT_MAX_TEMP,
    DEFAULT_MIN_TEMP,
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, PRECISION_TENTHS, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util.unit_conversion import (
    TemperatureConverter,
    TemperatureDeltaConverter,
)

from .const import (
    DOMAIN,
    HA_TO_WATTS_MODE,
    WATTS_TO_HA_ACTION,
    WATTS_TO_HA_MODE,
)
from .coordinator import WattsDataUpdateCoordinator
from .helpers import device_humidifier, device_model_name, device_temperature_unit
from .models import WattsDevice

# ---------------------------------------------------------------------------
# Pure data-mapping helpers (no HA dependency — fully unit-testable)
# ---------------------------------------------------------------------------

_HA_MODE_MAP: dict[str, HVACMode] = {
    "heat": HVACMode.HEAT,
    "cool": HVACMode.COOL,
    "heat_cool": HVACMode.HEAT_COOL,
    "off": HVACMode.OFF,
    "fan_only": HVACMode.FAN_ONLY,
    "dry": HVACMode.DRY,
}

_HA_ACTION_MAP: dict[str, HVACAction] = {
    "heating": HVACAction.HEATING,
    "cooling": HVACAction.COOLING,
    "off": HVACAction.OFF,
    "idle": HVACAction.IDLE,
}


def device_hvac_modes(device: WattsDevice) -> list[HVACMode]:
    if device.data is None or device.data.mode is None:
        return [HVACMode.OFF]
    return [
        _HA_MODE_MAP[ha]
        for w in device.data.mode.enum
        if (ha := WATTS_TO_HA_MODE.get(w)) is not None and ha in _HA_MODE_MAP
    ]


def device_hvac_mode(device: WattsDevice) -> HVACMode:
    if device.data is None or device.data.mode is None:
        return HVACMode.OFF
    ha = WATTS_TO_HA_MODE.get(device.data.mode.val, "off")
    # "Emer" maps to "emergency_heat" which has no HVACMode — fall back to HEAT
    return _HA_MODE_MAP.get(ha, HVACMode.HEAT)


def device_hvac_action(device: WattsDevice) -> HVACAction | None:
    if device.data is None or device.data.state is None:
        return None
    ha = WATTS_TO_HA_ACTION.get(device.data.state.op)
    if ha is None:
        return None
    return _HA_ACTION_MAP.get(ha)


def device_current_temperature(device: WattsDevice) -> float | None:
    """Reading from the sensor the target controls against.

    Setpoint controls name a numbered input (Sensor1) in Target.Sensor and
    send no Room sensor at all.
    """
    if device.data is None or device.data.sensors is None:
        return None
    named = device.data.target.sensor if device.data.target else None
    sensor = device.data.sensors.by_name(named) if named else None
    if sensor is None:
        sensor = device.data.sensors.room
    if sensor is None:
        return None
    return sensor.val if sensor.status == "Okay" else None


def device_current_humidity(device: WattsDevice) -> float | None:
    if device.data is None or device.data.sensors is None:
        return None
    rh = device.data.sensors.rh
    return rh.val if rh and rh.status == "Okay" else None


def device_target_temperature(device: WattsDevice) -> float | None:
    """Single setpoint — used in heat or cool mode."""
    mode = device_hvac_mode(device)
    if device.data is None or device.data.target is None:
        return None
    if mode == HVACMode.COOL:
        return device.data.target.cool
    return device.data.target.heat


def device_target_temp_high(device: WattsDevice) -> float | None:
    """Cool setpoint for heat_cool mode."""
    if device.data is None or device.data.target is None:
        return None
    return device.data.target.cool


def device_target_temp_low(device: WattsDevice) -> float | None:
    """Heat setpoint for heat_cool mode."""
    if device.data is None or device.data.target is None:
        return None
    return device.data.target.heat


def _mode_bounds(
    device: WattsDevice,
    heat: tuple[float | None, float | None],
    cool: tuple[float | None, float | None],
) -> tuple[float | None, float | None]:
    """Pick the heat or cool range, spanning both in heat_cool."""
    mode = device_hvac_mode(device)
    if mode == HVACMode.COOL:
        return cool
    if mode == HVACMode.HEAT_COOL:
        lows = [v for v in (heat[0], cool[0]) if v is not None]
        highs = [v for v in (heat[1], cool[1]) if v is not None]
        return (min(lows) if lows else None, max(highs) if highs else None)
    return heat


def _target_limits(device: WattsDevice) -> tuple[float | None, float | None]:
    """Settable range from Target's *Limit fields, sent by setpoint controls."""
    t = device.data.target if device.data else None
    if t is None:
        return None, None
    return _mode_bounds(
        device,
        (t.heat_min_limit, t.heat_max_limit),
        (t.cool_min_limit, t.cool_max_limit),
    )


def _schedule_bounds(device: WattsDevice) -> tuple[float | None, float | None]:
    """Settable range from the schedule, for the mode the device is in."""
    s = device.data.schedule if device.data else None
    if s is None:
        return None, None
    return _mode_bounds(device, (s.heat_min, s.heat_max), (s.cool_min, s.cool_max))


def _default_bound(device: WattsDevice, celsius_default: float) -> float:
    return float(
        TemperatureConverter.convert(
            celsius_default,
            UnitOfTemperature.CELSIUS,
            device_temperature_unit(device),
        )
    )


def device_min_temp(device: WattsDevice) -> float:
    """Lowest settable setpoint.

    Target.Min, else the mode's Target.*Limit (what setpoint controls such as
    the Tekmar 170 send instead), else the schedule's bound, else HA's own
    default in the device's unit. HA core compares the requested temperature
    against these, so they must never be None.
    """
    if device.data and device.data.target and device.data.target.min is not None:
        return device.data.target.min
    low, _ = _target_limits(device)
    if low is None:
        low, _ = _schedule_bounds(device)
    return low if low is not None else _default_bound(device, DEFAULT_MIN_TEMP)


def device_max_temp(device: WattsDevice) -> float:
    """Highest settable setpoint. See device_min_temp."""
    if device.data and device.data.target and device.data.target.max is not None:
        return device.data.target.max
    _, high = _target_limits(device)
    if high is None:
        _, high = _schedule_bounds(device)
    return high if high is not None else _default_bound(device, DEFAULT_MAX_TEMP)


def device_target_temp_step(device: WattsDevice, display_unit: str) -> float:
    """Setpoint increment, converted into the unit HA displays.

    HA core copies target_temperature_step into the state unconverted, so it is
    read in the system unit — unlike min_temp/max_temp, which it converts. The
    step is an interval, so it must not pick up Celsius/Fahrenheit's zero offset.
    """
    step = 1.0
    if device.data and device.data.target and device.data.target.steps is not None:
        step = device.data.target.steps
    return device_temp_interval(device, step, display_unit)


def device_temp_interval(
    device: WattsDevice, interval: float, display_unit: str
) -> float:
    """Convert an interval from the device's unit into `display_unit`."""
    native_unit = device_temperature_unit(device)
    if native_unit == display_unit:
        return interval
    return float(TemperatureDeltaConverter.convert(interval, native_unit, display_unit))


def device_floor_max_temp(device: WattsDevice) -> float:
    """Upper bound for the floor setpoint.

    FloorMax is absent on some controls and parses as 0, which would leave the
    entity with max == min == 0 and make HA core reject every setpoint.
    """
    sched = device.data.schedule if device.data else None
    if sched is not None and sched.floor_max > 0:
        return sched.floor_max
    return _default_bound(device, DEFAULT_MAX_TEMP)


def device_target_humidity(device: WattsDevice) -> float | None:
    hum = device_humidifier(device)
    return hum.val if hum else None


def device_min_humidity(device: WattsDevice) -> float:
    hum = device_humidifier(device)
    return hum.min if hum else 0.0


def device_max_humidity(device: WattsDevice) -> float:
    hum = device_humidifier(device)
    return hum.max if hum else 100.0


def device_supported_features(device: WattsDevice) -> ClimateEntityFeature:
    features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )
    if HVACMode.HEAT_COOL in device_hvac_modes(device):
        features |= ClimateEntityFeature.TARGET_TEMPERATURE_RANGE
    if device.data and device.data.fan and device.data.fan.enum:
        features |= ClimateEntityFeature.FAN_MODE
    if device_humidifier(device) is not None:
        features |= ClimateEntityFeature.TARGET_HUMIDITY
    return features


def device_schedule_active(device: WattsDevice) -> bool:
    if device.data is None or device.data.sched_enable is None:
        return False
    return device.data.sched_enable.val.lower() in ("on", "enabled")


# ---------------------------------------------------------------------------
# HA platform setup
# ---------------------------------------------------------------------------


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: WattsDataUpdateCoordinator = entry.runtime_data
    known_entity_ids: set[str] = set()

    @callback
    def _async_add_new() -> None:
        new: list[ClimateEntity] = []
        for device_id, device in coordinator.data.items():
            if device_id not in known_entity_ids:
                known_entity_ids.add(device_id)
                new.append(WattsClimateEntity(coordinator, device_id))

            floor_uid = f"{device_id}_floor"
            if floor_uid not in known_entity_ids and _has_floor(device):
                known_entity_ids.add(floor_uid)
                new.append(WattsFloorClimateEntity(coordinator, device_id))

        if new:
            async_add_entities(new)

    entry.async_on_unload(coordinator.async_add_listener(_async_add_new))
    _async_add_new()


def _has_floor(device: WattsDevice) -> bool:
    return (
        device.data is not None
        and device.data.sensors is not None
        and device.data.sensors.floor is not None
        and device.data.sensors.floor.status == "Okay"
        and device.data.schedule is not None
        and device.data.schedule.floor is not None
    )


# ---------------------------------------------------------------------------
# Entity
# ---------------------------------------------------------------------------


class WattsClimateEntity(CoordinatorEntity[WattsDataUpdateCoordinator], ClimateEntity):
    """Thermostat entity for a single Watts/Tekmar device."""

    _attr_has_entity_name = True
    _attr_name = None
    # HA core rounds readings to this before publishing them, and its default is
    # whole degrees on a Fahrenheit system — which discards the half-degrees a
    # Celsius-configured device reports.
    _attr_precision = PRECISION_TENTHS

    def __init__(
        self,
        coordinator: WattsDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self._attr_unique_id = device_id
        device = coordinator.data[device_id]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            name=device.name,
            model=device_model_name(device),
            manufacturer="Watts Home",
        )

    def _device(self) -> WattsDevice:
        return self.coordinator.data[self._device_id]  # KeyError → available=False

    @property
    def available(self) -> bool:
        if not self.coordinator.last_update_success:
            return False
        try:
            return self._device().is_connected
        except KeyError:
            return False

    @property
    def hvac_modes(self) -> list[HVACMode]:
        return device_hvac_modes(self._device())

    @property
    def hvac_mode(self) -> HVACMode:
        return device_hvac_mode(self._device())

    @property
    def hvac_action(self) -> HVACAction | None:
        return device_hvac_action(self._device())

    @property
    def native_current_temperature(self) -> float | None:
        return device_current_temperature(self._device())

    @property
    def current_humidity(self) -> float | None:
        return device_current_humidity(self._device())

    @property
    def native_target_temperature(self) -> float | None:
        if self.hvac_mode == HVACMode.HEAT_COOL:
            return None
        return device_target_temperature(self._device())

    @property
    def native_target_temperature_high(self) -> float | None:
        if self.hvac_mode != HVACMode.HEAT_COOL:
            return None
        return device_target_temp_high(self._device())

    @property
    def native_target_temperature_low(self) -> float | None:
        if self.hvac_mode != HVACMode.HEAT_COOL:
            return None
        return device_target_temp_low(self._device())

    @property
    def min_temp(self) -> float:
        return device_min_temp(self._device())

    @property
    def max_temp(self) -> float:
        return device_max_temp(self._device())

    @property
    def target_temperature_step(self) -> float:
        return device_target_temp_step(
            self._device(), self.hass.config.units.temperature_unit
        )

    @property
    def native_temperature_unit(self) -> str:
        return device_temperature_unit(self._device())

    # HA before 2026.11 reads the pre-native names; defining both keeps it
    # working without tripping the 2026.11 deprecation warning.
    current_temperature = native_current_temperature
    target_temperature = native_target_temperature
    target_temperature_high = native_target_temperature_high
    target_temperature_low = native_target_temperature_low
    temperature_unit = native_temperature_unit

    @property
    def fan_mode(self) -> str | None:
        d = self._device()
        return d.data.fan.val if d.data and d.data.fan else None

    @property
    def fan_modes(self) -> list[str] | None:
        d = self._device()
        return d.data.fan.enum if d.data and d.data.fan else None

    @property
    def target_humidity(self) -> float | None:
        return device_target_humidity(self._device())

    @property
    def min_humidity(self) -> float:
        return device_min_humidity(self._device())

    @property
    def max_humidity(self) -> float:
        return device_max_humidity(self._device())

    @property
    def supported_features(self) -> ClimateEntityFeature:
        return device_supported_features(self._device())

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        watts_mode = HA_TO_WATTS_MODE[hvac_mode]
        client = await self.coordinator.async_get_client()
        await client.set_mode(self._device_id, watts_mode)

        def _update(d: WattsDevice) -> None:
            if d.data and d.data.mode:
                d.data.mode.val = watts_mode

        self.coordinator.optimistic_update(self._device_id, _update)
        await client.refresh_device(self._device_id)
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self) -> None:
        modes = [m for m in self.hvac_modes if m != HVACMode.OFF]
        if modes:
            await self.async_set_hvac_mode(modes[0])

    async def async_turn_off(self) -> None:
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        device = self._device()
        sched = device_schedule_active(device)
        client = await self.coordinator.async_get_client()

        current_heat = (
            device.data.target.heat
            if device.data
            and device.data.target
            and device.data.target.heat is not None
            else self.min_temp
        )
        current_cool = (
            device.data.target.cool
            if device.data
            and device.data.target
            and device.data.target.cool is not None
            else self.max_temp
        )

        if ATTR_TARGET_TEMP_HIGH in kwargs or ATTR_TARGET_TEMP_LOW in kwargs:
            heat = kwargs.get(ATTR_TARGET_TEMP_LOW, current_heat)
            cool = kwargs.get(ATTR_TARGET_TEMP_HIGH, current_cool)
        else:
            temp = kwargs.get(ATTR_TEMPERATURE)
            mode = device_hvac_mode(device)
            if mode == HVACMode.COOL:
                heat, cool = current_heat, temp
            else:
                heat, cool = temp, current_cool

        def _update(d: WattsDevice) -> None:
            if d.data and d.data.target:
                d.data.target.heat = heat
                d.data.target.cool = cool

        await client.set_temperature(self._device_id, sched, heat, cool)
        self.coordinator.optimistic_update(self._device_id, _update)
        await client.refresh_device(self._device_id)
        await self.coordinator.async_request_refresh()

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        client = await self.coordinator.async_get_client()
        await client.set_fan_mode(self._device_id, fan_mode)

        def _update(d: WattsDevice) -> None:
            if d.data and d.data.fan:
                d.data.fan.val = fan_mode

        self.coordinator.optimistic_update(self._device_id, _update)
        await client.refresh_device(self._device_id)
        await self.coordinator.async_request_refresh()

    async def async_set_humidity(self, humidity: int) -> None:
        target = float(humidity)
        client = await self.coordinator.async_get_client()
        await client.set_humidity_setpoint(self._device_id, target)

        def _update(d: WattsDevice) -> None:
            if d.data and d.data.hum:
                d.data.hum.val = target

        self.coordinator.optimistic_update(self._device_id, _update)
        await client.refresh_device(self._device_id)
        await self.coordinator.async_request_refresh()


# ---------------------------------------------------------------------------
# Floor heating climate entity
# ---------------------------------------------------------------------------


class WattsFloorClimateEntity(
    CoordinatorEntity[WattsDataUpdateCoordinator], ClimateEntity
):
    """Heat-only climate entity for radiant floor heating.

    Shows floor slab temperature and the occupied floor minimum
    (Schedule.Floor.W) as the target. Set target to 0 to disable.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "floor"
    _attr_hvac_modes = [HVACMode.HEAT]
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE
    _attr_precision = PRECISION_TENTHS

    def __init__(self, coordinator: WattsDataUpdateCoordinator, device_id: str) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self._attr_unique_id = f"{device_id}_floor"
        device = coordinator.data[device_id]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            name=device.name,
            model=device_model_name(device),
            manufacturer="Watts Home",
        )

    def _device(self) -> WattsDevice:
        return self.coordinator.data[self._device_id]

    @property
    def available(self) -> bool:
        if not self.coordinator.last_update_success:
            return False
        try:
            d = self._device()
            s = d.data.sensors if d.data else None
            return (
                d.is_connected
                and s is not None
                and s.floor is not None
                and s.floor.status == "Okay"
            )
        except KeyError:
            return False

    @property
    def hvac_mode(self) -> HVACMode:
        return HVACMode.HEAT

    @property
    def hvac_action(self) -> HVACAction:
        d = self._device()
        if (
            d.data
            and d.data.mode
            and d.data.sensors
            and d.data.sensors.floor
            and d.data.schedule
            and d.data.schedule.floor
        ):
            mode = d.data.mode.val
            if mode not in ("Heat", "Auto", "Emer"):
                return HVACAction.IDLE
            target = d.data.schedule.floor.w
            current = d.data.sensors.floor.val
            if target > 0 and current < target:
                return HVACAction.HEATING
        return HVACAction.IDLE

    @property
    def native_current_temperature(self) -> float | None:
        d = self._device()
        if d.data and d.data.sensors and d.data.sensors.floor:
            f = d.data.sensors.floor
            return f.val if f.status == "Okay" else None
        return None

    @property
    def native_target_temperature(self) -> float | None:
        d = self._device()
        if d.data and d.data.schedule and d.data.schedule.floor:
            return d.data.schedule.floor.w
        return None

    @property
    def min_temp(self) -> float:
        return 0

    @property
    def max_temp(self) -> float:
        return device_floor_max_temp(self._device())

    @property
    def target_temperature_step(self) -> float:
        return device_temp_interval(
            self._device(), 1.0, self.hass.config.units.temperature_unit
        )

    @property
    def native_temperature_unit(self) -> str:
        return device_temperature_unit(self._device())

    # See WattsClimateEntity.
    current_temperature = native_current_temperature
    target_temperature = native_target_temperature
    temperature_unit = native_temperature_unit

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        pass

    async def async_set_temperature(self, **kwargs: Any) -> None:
        temp = kwargs.get(ATTR_TEMPERATURE)
        if temp is None:
            return

        device = self._device()
        current_a = 0.0
        if device.data and device.data.schedule and device.data.schedule.floor:
            current_a = device.data.schedule.floor.a

        client = await self.coordinator.async_get_client()
        await client.set_floor_min(self._device_id, temp, current_a)

        def _update(d: WattsDevice) -> None:
            if d.data and d.data.schedule and d.data.schedule.floor:
                d.data.schedule.floor.w = temp

        self.coordinator.optimistic_update(self._device_id, _update)
        await client.refresh_device(self._device_id)
        await self.coordinator.async_request_refresh()
