"""Gemeinsame Basis: alle Entitäten hängen an einem Gerät „HomeAtlas“."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import HomeAtlasCoordinator


class HomeAtlasEntity(CoordinatorEntity[HomeAtlasCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: HomeAtlasCoordinator, entry_id: str, key: str) -> None:
        super().__init__(coordinator)
        self._key = key
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)}, name="HomeAtlas", manufacturer="HomeAtlas", entry_type=DeviceEntryType.SERVICE,
            configuration_url=coordinator.url, sw_version=(coordinator.data or {}).get("version"),
        )
