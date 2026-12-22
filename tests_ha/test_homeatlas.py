"""Tests der Home-Assistant-Integration (laufen mit pytest-homeassistant-custom-component, nicht in der App-CI)."""
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.homeatlas.const import CONF_TOKEN, CONF_URL, DOMAIN
from custom_components.homeatlas.coordinator import HomeAtlasAuthError, HomeAtlasConnectError

SUMMARY = {"level": "bad", "devices": 40, "online": 38, "offline": 2, "checks_down": 1, "hosts_need_action": 1, "updates_pending": 12,
           "security_updates": 3, "firmware_pending": 2, "certs_expiring": 0, "backups_failing": 1, "tasks_open": 4, "tasks_overdue": 1,
           "problem_count": 3, "problems": ["QNAP ist nicht erreichbar"], "version": "0.39.0"}
FETCH = "custom_components.homeatlas.coordinator.fetch_summary"
FLOW_FETCH = "custom_components.homeatlas.config_flow.fetch_summary"


async def test_flow_creates_entry(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    with patch(FLOW_FETCH, return_value=SUMMARY), patch(FETCH, return_value=SUMMARY):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: "http://homeatlas:8099/", CONF_TOKEN: " ha_x "})
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_URL: "http://homeatlas:8099", CONF_TOKEN: "ha_x"}


async def test_flow_errors(hass: HomeAssistant) -> None:
    for err, key in ((HomeAtlasAuthError, "invalid_auth"), (HomeAtlasConnectError("x"), "cannot_connect")):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        with patch(FLOW_FETCH, side_effect=err):
            result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: "http://homeatlas:8099", CONF_TOKEN: "ha_x"})
        assert result["errors"] == {"base": key}
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: "homeatlas:8099", CONF_TOKEN: "ha_x"})
    assert result["errors"] == {"base": "invalid_url"}


async def test_entities(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_URL: "http://homeatlas:8099", CONF_TOKEN: "ha_x"}, unique_id="http://homeatlas:8099")
    entry.add_to_hass(hass)
    with patch(FETCH, return_value=SUMMARY):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    states = {s.entity_id: s for s in hass.states.async_all() if s.entity_id.startswith(("sensor.homeatlas", "binary_sensor.homeatlas"))}
    assert len(states) == 15
    by_key = {s.entity_id: s.state for s in states.values()}
    assert "bad" in by_key.values()
    level = next(s for s in states.values() if s.state == "bad")
    assert level.attributes["problems"] == ["QNAP ist nicht erreichbar"]
    assert next(s for s in states.values() if s.entity_id.startswith("binary_sensor.")).state == "on"
    assert sorted(v for v in by_key.values() if v.isdigit()) == sorted(str(SUMMARY[k]) for k in SUMMARY if isinstance(SUMMARY[k], int))
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_unreachable_means_retry(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_URL: "http://homeatlas:8099", CONF_TOKEN: "ha_x"})
    entry.add_to_hass(hass)
    with patch(FETCH, side_effect=HomeAtlasConnectError("aus")):
        assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is config_entries.ConfigEntryState.SETUP_RETRY
