"""Pydantic v2 models for Watts Home API device responses."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class WattsSensor(BaseModel):
    val: float = Field(alias="Val")
    status: str = Field(alias="Status")


class WattsSensors(BaseModel):
    # Setpoint controls report numbered inputs (Sensor1, ...) instead of Room.
    model_config = ConfigDict(extra="allow")

    room: WattsSensor | None = Field(None, alias="Room")
    floor: WattsSensor | None = Field(None, alias="Floor")
    outdoor: WattsSensor | None = Field(None, alias="Outdoor")
    rh: WattsSensor | None = Field(None, alias="RH")

    def by_name(self, name: str) -> WattsSensor | None:
        """Look up a sensor by the name the API uses for it."""
        declared = {
            "room": self.room,
            "floor": self.floor,
            "outdoor": self.outdoor,
            "rh": self.rh,
        }
        if (sensor := declared.get(name.lower())) is not None:
            return sensor
        raw = (self.model_extra or {}).get(name)
        if isinstance(raw, dict):
            try:
                return WattsSensor.model_validate(raw)
            except ValidationError:
                return None
        return None


class WattsState(BaseModel):
    op: str = Field(alias="Op")
    sub: str = Field("None", alias="Sub")


class WattsMode(BaseModel):
    val: str = Field(alias="Val")
    enum: list[str] = Field(alias="Enum")


class WattsTarget(BaseModel):
    sensor: str | None = Field(None, alias="Sensor")
    heat: float | None = Field(None, alias="Heat")
    cool: float | None = Field(None, alias="Cool")
    min: float | None = Field(None, alias="Min")
    max: float | None = Field(None, alias="Max")
    steps: float | None = Field(None, alias="Steps")
    heat_min_limit: float | None = Field(None, alias="HeatMinLimit")
    heat_max_limit: float | None = Field(None, alias="HeatMaxLimit")
    cool_min_limit: float | None = Field(None, alias="CoolMinLimit")
    cool_max_limit: float | None = Field(None, alias="CoolMaxLimit")


class WattsTempUnits(BaseModel):
    val: str = Field(alias="Val")


class WattsFan(BaseModel):
    active: int = Field(0, alias="Active")
    val: str = Field(alias="Val")
    enum: list[str] = Field(alias="Enum")
    relay: int = Field(0, alias="Relay")


class WattsSchedEnable(BaseModel):
    active: int = Field(0, alias="Active")
    val: str = Field(alias="Val")
    enum: list[str] = Field(default_factory=list, alias="Enum")


class WattsHumControl(BaseModel):
    active: int = Field(0, alias="Active")
    val: float = Field(alias="Val")
    min: float = Field(alias="Min")
    max: float = Field(alias="Max")
    steps: float = Field(alias="Steps")


class WattsFloorSetpoint(BaseModel):
    w: float = Field(0, alias="W")
    a: float = Field(0, alias="A")


class WattsSchedule(BaseModel):
    sched_active: int = Field(0, alias="SchedActive")
    heat_active: int = Field(0, alias="HeatActive")
    cool_active: int = Field(0, alias="CoolActive")
    floor_active: int = Field(0, alias="FloorActive")
    floor: WattsFloorSetpoint | None = Field(None, alias="Floor")
    floor_min: float = Field(0, alias="FloorMin")
    floor_max: float = Field(0, alias="FloorMax")
    heat_min: float | None = Field(None, alias="HeatMin")
    heat_max: float | None = Field(None, alias="HeatMax")
    cool_min: float | None = Field(None, alias="CoolMin")
    cool_max: float | None = Field(None, alias="CoolMax")


class WattsEnergyChannel(BaseModel):
    daily: list[float] = Field(default_factory=list, alias="Daily")
    monthly: list[float] = Field(default_factory=list, alias="Monthly")


class WattsEnergy(BaseModel):
    heat: WattsEnergyChannel | None = Field(None, alias="Heat")
    cool: WattsEnergyChannel | None = Field(None, alias="Cool")


class WattsLocation(BaseModel):
    location_id: str = Field(alias="locationId")
    name: str = ""
    away_state: int = Field(0, alias="awayState")
    user_type: int = Field(0, alias="userType")


class WattsDeviceData(BaseModel):
    sensors: WattsSensors | None = Field(None, alias="Sensors")
    state: WattsState | None = Field(None, alias="State")
    mode: WattsMode | None = Field(None, alias="Mode")
    target: WattsTarget | None = Field(None, alias="Target")
    temp_units: WattsTempUnits | None = Field(None, alias="TempUnits")
    sched_enable: WattsSchedEnable | None = Field(None, alias="SchedEnable")
    fan: WattsFan | None = Field(None, alias="Fan")
    hum: WattsHumControl | None = Field(None, alias="Hum")
    dehum: WattsHumControl | None = Field(None, alias="Dehum")
    schedule: WattsSchedule | None = Field(None, alias="Schedule")
    energy: WattsEnergy | None = Field(None, alias="Energy")
    date_time: datetime | None = Field(None, alias="DateTime")
    tz_offset: int = Field(0, alias="TZOffset")


class WattsDevice(BaseModel):
    device_id: str = Field(alias="deviceId")
    name: str
    model_number: str = Field(alias="modelNumber")
    device_type: str | None = Field(None, alias="deviceType")
    is_connected: bool = Field(alias="isConnected")
    data: WattsDeviceData | None = None
    location: WattsLocation | None = None
