"""Number platform for the Watts Home (Tekmar) integration."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import WattsApiClient
from .const import DOMAIN
from .coordinator import WattsDataUpdateCoordinator
from .helpers import device_dehumidifier, device_humidifier, device_model_name
from .models import WattsDevice, WattsHumControl


@dataclass(frozen=True, kw_only=True)
class WattsHumiditySetpointDescription(NumberEntityDescription):
    """A humidity setpoint: which control it reads and how it writes it."""

    control: Callable[[WattsDevice], WattsHumControl | None]
    write: Callable[[WattsApiClient, str, float], Awaitable[None]]


HUMIDITY_SETPOINTS: tuple[WattsHumiditySetpointDescription, ...] = (
    WattsHumiditySetpointDescription(
        key="hum_setpoint",
        translation_key="humidifier_setpoint",
        control=device_humidifier,
        write=lambda client, device_id, value: client.set_humidity_setpoint(
            device_id, value
        ),
    ),
    WattsHumiditySetpointDescription(
        key="dehum_setpoint",
        translation_key="dehumidifier_setpoint",
        control=device_dehumidifier,
        write=lambda client, device_id, value: client.set_dehumidity_setpoint(
            device_id, value
        ),
    ),
)


def device_humidity_setpoints(
    device: WattsDevice,
) -> list[WattsHumiditySetpointDescription]:
    """The humidity setpoints the thermostat has enabled."""
    return [d for d in HUMIDITY_SETPOINTS if d.control(device) is not None]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: WattsDataUpdateCoordinator = entry.runtime_data
    known_entity_ids: set[str] = set()

    @callback
    def _async_add_new() -> None:
        new: list[NumberEntity] = []
        for device_id, device in coordinator.data.items():
            for description in device_humidity_setpoints(device):
                uid = f"{device_id}_{description.key}"
                if uid not in known_entity_ids:
                    known_entity_ids.add(uid)
                    new.append(
                        WattsHumiditySetpointNumber(coordinator, device_id, description)
                    )
        if new:
            async_add_entities(new)

    entry.async_on_unload(coordinator.async_add_listener(_async_add_new))
    _async_add_new()


def _device_info(device: WattsDevice) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, device.device_id)},
        name=device.name,
        model=device_model_name(device),
        manufacturer="Watts Home",
    )


class WattsHumiditySetpointNumber(
    CoordinatorEntity[WattsDataUpdateCoordinator], NumberEntity
):
    """Humidifier or dehumidifier setpoint for a Watts/Tekmar device."""

    entity_description: WattsHumiditySetpointDescription
    _attr_device_class = NumberDeviceClass.HUMIDITY
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.BOX
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: WattsDataUpdateCoordinator,
        device_id: str,
        description: WattsHumiditySetpointDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._device_id = device_id
        self._attr_unique_id = f"{device_id}_{description.key}"
        self._attr_device_info = _device_info(coordinator.data[device_id])

    def _control(self) -> WattsHumControl | None:
        device = self.coordinator.data.get(self._device_id)
        return self.entity_description.control(device) if device else None

    @property
    def available(self) -> bool:
        if not self.coordinator.last_update_success:
            return False
        device = self.coordinator.data.get(self._device_id)
        return (
            device is not None and device.is_connected and self._control() is not None
        )

    @property
    def native_value(self) -> float | None:
        control = self._control()
        return control.val if control else None

    @property
    def native_min_value(self) -> float:
        control = self._control()
        return control.min if control else 0.0

    @property
    def native_max_value(self) -> float:
        control = self._control()
        return control.max if control else 100.0

    @property
    def native_step(self) -> float:
        control = self._control()
        return control.steps if control else 1.0

    async def async_set_native_value(self, value: float) -> None:
        client = await self.coordinator.async_get_client()
        await self.entity_description.write(client, self._device_id, value)

        def _update(d: WattsDevice) -> None:
            if (control := self.entity_description.control(d)) is not None:
                control.val = value

        self.coordinator.optimistic_update(self._device_id, _update)
        await client.refresh_device(self._device_id)
        await self.coordinator.async_request_refresh()
