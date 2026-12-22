"""Sensoren: Ampel und Zähler."""
from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import HomeAtlasEntity

COUNTERS = ("devices", "online", "offline", "checks_down", "hosts_need_action", "updates_pending", "security_updates",
            "firmware_pending", "certs_expiring", "backups_failing", "tasks_open", "tasks_overdue", "problem_count")
ICONS = {"devices": "mdi:devices", "online": "mdi:lan-connect", "offline": "mdi:lan-disconnect", "checks_down": "mdi:heart-broken",
         "hosts_need_action": "mdi:server-security", "updates_pending": "mdi:package-up", "security_updates": "mdi:shield-alert",
         "firmware_pending": "mdi:chip", "certs_expiring": "mdi:certificate", "backups_failing": "mdi:backup-restore",
         "tasks_open": "mdi:clipboard-list", "tasks_overdue": "mdi:clipboard-alert", "problem_count": "mdi:alert-circle"}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([HomeAtlasLevel(coordinator, entry.entry_id), *(HomeAtlasCounter(coordinator, entry.entry_id, k) for k in COUNTERS)])


class HomeAtlasLevel(HomeAtlasEntity, SensorEntity):
    """Ampel: ok, warn oder bad. Die Liste der Probleme steht als Attribut dabei."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["ok", "warn", "bad"]
    _attr_icon = "mdi:traffic-light"

    def __init__(self, coordinator, entry_id: str) -> None:
        super().__init__(coordinator, entry_id, "level")

    @property
    def native_value(self) -> str | None:
        value = (self.coordinator.data or {}).get("level")
        return value if value in self._attr_options else None

    @property
    def extra_state_attributes(self) -> dict:
        return {"problems": (self.coordinator.data or {}).get("problems") or []}


class HomeAtlasCounter(HomeAtlasEntity, SensorEntity):
    """Ein Zähler aus dem Kurzstatus."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, entry_id: str, key: str) -> None:
        super().__init__(coordinator, entry_id, key)
        self._attr_icon = ICONS.get(key)

    @property
    def native_value(self) -> int | None:
        value = (self.coordinator.data or {}).get(self._key)
        return value if isinstance(value, int) else None
