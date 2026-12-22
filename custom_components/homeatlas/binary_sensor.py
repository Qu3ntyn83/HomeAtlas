"""Binärsensor: Gibt es ein Problem, das Handeln verlangt?"""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import HomeAtlasEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([HomeAtlasProblem(hass.data[DOMAIN][entry.entry_id], entry.entry_id)])


class HomeAtlasProblem(HomeAtlasEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator, entry_id: str) -> None:
        super().__init__(coordinator, entry_id, "problem")

    @property
    def is_on(self) -> bool | None:
        level = (self.coordinator.data or {}).get("level")
        return None if level is None else level == "bad"

    @property
    def extra_state_attributes(self) -> dict:
        return {"problems": (self.coordinator.data or {}).get("problems") or []}
