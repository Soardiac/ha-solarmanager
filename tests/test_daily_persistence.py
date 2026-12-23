"""Persistenz der Tageszähler: laufend, beim Neuladen und ohne veraltete Nachzügler."""
from datetime import timedelta

import pytest
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.solarmanager.const import (
    CONF_HOST,
    CONF_MODE,
    CONF_SCHEME,
    DOMAIN,
    MODE_LOCAL,
)

HOST = "192.0.2.10"


@pytest.fixture
async def entry(hass, aioclient_mock, freezer):
    # Mittag: der Test überquert keine Mitternacht
    freezer.move_to("2026-08-01 10:00:00+00:00")
    aioclient_mock.get(f"http://{HOST}/v2/point", json={"iv": 10, "pW": 3600, "cW": 1000})
    aioclient_mock.get(f"http://{HOST}/v2/devices", json=[])
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_MODE: MODE_LOCAL, CONF_HOST: HOST, CONF_SCHEME: "http"},
        version=1,
        minor_version=3,
    )
    entry.add_to_hass(hass)
    await _setup(hass, entry)
    return entry


async def _setup(hass, entry) -> None:
    async with entry.setup_lock:
        await entry.async_setup(hass)
    await hass.async_block_till_done()


async def _unload(hass, entry) -> None:
    async with entry.setup_lock:
        assert await entry.async_unload(hass)
    await hass.async_block_till_done()


async def _poll(hass, entry, freezer, times: int) -> None:
    """Alle 10 s abfragen: 3600 W ergeben 10 Wh je Abfrage."""
    for _ in range(times):
        freezer.tick(timedelta(seconds=10))
        await entry.runtime_data.async_refresh()
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done()


def _stored_wh(hass_storage, entry) -> float | None:
    stored = hass_storage.get(f"{DOMAIN}.{entry.entry_id}_daily")
    return stored["data"]["local_production_wh"] if stored else None


async def test_counters_are_saved_while_running(hass, hass_storage, entry, freezer):
    """Der Poll (10 s) ist kürzer als die Speicherverzögerung (60 s) und darf das
    Speichern nicht endlos hinausschieben, sonst fehlt nach einem Absturz der Tag."""
    await _poll(hass, entry, freezer, 30)

    first = _stored_wh(hass_storage, entry)
    assert first is not None and first > 0

    await _poll(hass, entry, freezer, 30)
    assert _stored_wh(hass_storage, entry) > first


async def test_reload_keeps_counters(hass, hass_storage, entry, freezer):
    await _poll(hass, entry, freezer, 3)
    before = entry.runtime_data.data["stat_production"]
    assert before > 0

    await _unload(hass, entry)
    await _setup(hass, entry)

    assert entry.runtime_data.data["stat_production"] == pytest.approx(before)


async def test_unloaded_coordinator_does_not_overwrite_newer_data(
    hass, hass_storage, entry, freezer
):
    """Eine beim Entladen noch laufende Abfrage darf später nichts mehr speichern."""
    await _poll(hass, entry, freezer, 2)
    old = entry.runtime_data
    await _unload(hass, entry)
    saved = _stored_wh(hass_storage, entry)
    assert saved == pytest.approx(old.data["stat_production"])

    freezer.tick(timedelta(seconds=10))
    await old.async_refresh()
    freezer.tick(timedelta(seconds=120))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()

    assert _stored_wh(hass_storage, entry) == saved
