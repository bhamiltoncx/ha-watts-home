"""Shared helper functions for the Watts Home (Tekmar) integration."""

from __future__ import annotations

from homeassistant.const import UnitOfTemperature

from .const import MODEL_NAMES
from .models import WattsDevice, WattsHumControl, WattsSchedEnable


def device_temperature_unit(device: WattsDevice) -> str:
    if device.data is None or device.data.temp_units is None:
        return UnitOfTemperature.CELSIUS
    return (
        UnitOfTemperature.FAHRENHEIT
        if device.data.temp_units.val == "F"
        else UnitOfTemperature.CELSIUS
    )


def device_model_name(device: WattsDevice) -> str:
    """Catalogue name if we know the model, else name it by its device type."""
    if (name := MODEL_NAMES.get(device.model_number)) is not None:
        return name
    if device.device_type:
        return f"Tekmar {device.device_type} {device.model_number}"
    return f"Tekmar {device.model_number}"


def device_humidifier(device: WattsDevice) -> WattsHumControl | None:
    """The humidifier control, or None unless the thermostat has one enabled.

    The cloud sends Hum and Dehum blocks on every 563 whether or not the
    equipment is installed; Active says whether it is.
    """
    hum = device.data.hum if device.data else None
    return hum if hum is not None and hum.active == 1 else None


def device_dehumidifier(device: WattsDevice) -> WattsHumControl | None:
    """The dehumidifier control, or None unless the thermostat has one enabled."""
    dehum = device.data.dehum if device.data else None
    return dehum if dehum is not None and dehum.active == 1 else None


def device_schedule_active(device: WattsDevice) -> bool:
    if device.data is None or device.data.sched_enable is None:
        return False
    return device.data.sched_enable.val.lower() in ("on", "enabled")


def device_schedule_control(device: WattsDevice) -> WattsSchedEnable | None:
    """The onboard schedule on/off setting, if HA can switch it."""
    sched = device.data.sched_enable if device.data else None
    if sched is None or sched.active != 1 or not {"On", "Off"} <= set(sched.enum):
        return None
    return sched
