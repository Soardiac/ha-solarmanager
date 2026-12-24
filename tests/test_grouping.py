"""Geräte mit gleichem Tag zusammenfassen: Regeln und Registry-Umstellung."""
import pytest
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.solarmanager import async_remove_config_entry_device
from custom_components.solarmanager.const import (
    CLOUD_BASE,
    CONF_API_KEY,
    CONF_CLOUD_API_KEY,
    CONF_CLOUD_EXTENSION,
    CONF_HOST,
    CONF_MERGE_TAGGED,
    CONF_MODE,
    CONF_SCHEME,
    CONF_SM_ID,
    DOMAIN,
    MODE_LOCAL,
    PRIORITY_DEVICE_TYPES,
)
from custom_components.solarmanager.coordinator import _parse_device_items
from custom_components.solarmanager.grouping import (
    SENSOR_TYPES,
    MergedDevice,
    dump_merged,
    load_merged,
    merge_by_tag,
)

HOST = "192.0.2.10"
CLOUD_DEVICES_URL = f"{CLOUD_BASE}/v3/users/SM1/devices"

# Aufbau einer realen Anlage: Boiler mit Relais, Temperaturfühler und Energiemessung
DEVICES = [
    {"_id": "heater", "type": "waterheater", "deviceKey": "1StepOnOff", "tag": "Boiler",
     "priority": 3, "data": {"waterHeaterMode": 1, "powerSettingPercent": 100}},
    {"_id": "temp", "type": "temperature", "deviceKey": "Shelly", "tag": "Boiler", "priority": 3, "data": {}},
    {"_id": "meter", "type": "energymeasurement", "deviceKey": "Shelly PM Mini", "tag": "Boiler",
     "priority": 3, "data": {}},
    {"_id": "washer", "type": "energymeasurement", "deviceKey": "Shelly 1PM", "tag": "Waschmaschine",
     "priority": 5, "data": {}},
]
LOCAL_DEVICES = [
    {"deviceId": d["_id"], "description": d["tag"], "type": d["type"]} for d in DEVICES
]
POINT = {
    "t": "2026-12-23T10:00:00Z", "iv": 10, "pW": 1000, "cW": 500,
    "devices": [
        {"_id": "heater", "signal": "connected", "temperature": 64.4, "power": 1},
        {"_id": "temp", "signal": "connected", "temperature": 64.3},
        {"_id": "meter", "signal": "connected", "activeDevice": 0},
        {"_id": "washer", "signal": "connected", "power": 0},
    ],
}


def _dev(dev_id: str, typ: str, tag: str | None = "T", key: str = "Shelly") -> dict:
    return {"_id": dev_id, "type": typ, "deviceKey": key, **({"tag": tag} if tag else {})}


def _merge(*devices: dict) -> dict[str, MergedDevice]:
    return merge_by_tag(_parse_device_items(list(devices)))


# -------------------- Regeln --------------------

def test_meters_join_the_controllable_device():
    assert merge_by_tag(_parse_device_items(DEVICES)) == {
        "temp": MergedDevice("heater", "Shelly"),
        "meter": MergedDevice("heater", "Shelly PM Mini"),
    }


def test_two_controllable_devices_stay_separate():
    assert _merge(_dev("a", "smartplug"), _dev("b", "smartplug"), _dev("m", "temperature")) == {}


def test_only_sensors_use_the_single_meter_as_main():
    assert _merge(_dev("t", "temperature"), _dev("m", "energymeasurement")) == {
        "t": MergedDevice("m", "Shelly")
    }
    assert _merge(_dev("m1", "energymeasurement"), _dev("m2", "energymeasurement")) == {}
    assert _merge(_dev("t1", "temperature"), _dev("t2", "temperature")) == {}


def test_untagged_devices_are_never_merged():
    assert _merge(_dev("a", "waterheater", None), _dev("b", "temperature", None)) == {}
    assert _merge(_dev("a", "waterheater", " "), _dev("b", "temperature", " ")) == {}


def test_same_model_gets_numbered_label():
    merged = _merge(_dev("t2", "temperature"), _dev("h", "waterheater"), _dev("t1", "temperature"))
    assert merged == {"t1": MergedDevice("h", "Shelly"), "t2": MergedDevice("h", "Shelly 2")}


def test_sensor_types_have_no_controls():
    """Sonst entstünden am Hauptgerät doppelte Steuer-Entitäten."""
    assert not SENSOR_TYPES & PRIORITY_DEVICE_TYPES


def test_store_roundtrip():
    merged = {"t": MergedDevice("h", "Shelly")}
    assert load_merged(dump_merged(merged)) == merged
    assert load_merged(None) == {}


@pytest.mark.parametrize("stored", [[], "kaputt", 1])
def test_load_ignores_unusable_store(stored):
    assert load_merged(stored) == {}


@pytest.mark.parametrize("value", [None, 1, "ab", {}, [], ["main"], ["main", "Shelly", "x"], ["main", None]])
def test_load_skips_only_unusable_entries(value):
    stored = {"bad": value, "good": ["main", "Shelly"]}
    assert load_merged(stored) == {"good": MergedDevice("main", "Shelly")}


# -------------------- Setup mit echten Plattformen --------------------

def _entry(hass, *, merge: bool, extension: bool = True) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_MODE: MODE_LOCAL, CONF_HOST: HOST, CONF_SCHEME: "http", CONF_API_KEY: None,
              CONF_SM_ID: "SM1", CONF_CLOUD_API_KEY: "k"},
        options={CONF_CLOUD_EXTENSION: extension, CONF_MERGE_TAGGED: merge},
        version=1,
        minor_version=3,
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def api(aioclient_mock):
    def mock(*, cloud_ok: bool = True) -> None:
        aioclient_mock.clear_requests()
        aioclient_mock.get(f"http://{HOST}/v2/point", json=POINT)
        aioclient_mock.get(f"http://{HOST}/v2/devices", json=LOCAL_DEVICES)
        status = 200 if cloud_ok else 503
        aioclient_mock.post(f"{CLOUD_BASE}/v3/auth/refresh", status=status, json={"access_token": "t"})
        aioclient_mock.get(CLOUD_DEVICES_URL, status=status, json=DEVICES)
        aioclient_mock.get(f"{CLOUD_BASE}/v3/users/SM1/data/forecast", status=status, json={"data": []})
        aioclient_mock.get(f"{CLOUD_BASE}/v1/info/gateway/SM1", status=status, json={})

    mock()
    return mock


async def _setup(hass, entry) -> None:
    async with entry.setup_lock:
        await entry.async_setup(hass)
    await hass.async_block_till_done()


async def _reload(hass, entry, *, merge: bool | None = None) -> None:
    async with entry.setup_lock:
        assert await entry.async_unload(hass)
    if merge is not None:
        hass.config_entries.async_update_entry(
            entry, options={**entry.options, CONF_MERGE_TAGGED: merge}
        )
    await _setup(hass, entry)


def _device(hass, entry, dev_id: str) -> dr.DeviceEntry | None:
    return dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, f"device_{dev_id}"), entry.entry_id
    )


def _entity_ids(hass, entry) -> dict[str, str]:
    return {
        e.unique_id: e.entity_id
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    }


def _names(hass, device) -> list[str]:
    return sorted(
        e.original_name
        for e in er.async_entries_for_device(er.async_get(hass), device.id, include_disabled_entities=True)
    )


async def test_new_entry_creates_one_device_per_tag(hass, api):
    entry = _entry(hass, merge=True)
    await _setup(hass, entry)

    heater = _device(hass, entry, "heater")
    assert heater.name == "Boiler"
    assert _device(hass, entry, "temp") is None
    assert _device(hass, entry, "meter") is None
    assert _device(hass, entry, "washer").name == "Waschmaschine"

    names = _names(hass, heater)
    # Je Plattform eindeutig („Power“ gibt es am Boiler als Sensor und als Number)
    per_platform = [
        (e.domain, e.original_name)
        for e in er.async_entries_for_device(er.async_get(hass), heater.id, include_disabled_entities=True)
    ]
    assert len(per_platform) == len(set(per_platform))
    assert {"Temperature", "Temperature (Shelly)"} <= set(names)
    assert sum("(Shelly PM Mini)" in n for n in names) == 2
    # Jede Entität zeigt weiterhin den Wert ihres eigenen Geräts
    temps = {
        s.state for s in hass.states.async_all("sensor")
        if s.attributes.get("device_class") == "temperature"
    }
    assert temps == {"64.4", "64.3"}


async def test_switching_on_and_off_keeps_entities(hass, api):
    entry = _entry(hass, merge=False)
    await _setup(hass, entry)
    before = _entity_ids(hass, entry)
    heater, temp = _device(hass, entry, "heater"), _device(hass, entry, "temp")
    assert temp is not None and _names(hass, temp).count("Temperature") == 1
    area = ar.async_get(hass).async_create("Keller")
    dr.async_get(hass).async_update_device(temp.id, area_id=area.id, name_by_user="Fühler")
    # Eine von Hand deaktivierte Entität muss ebenfalls mit umziehen
    disabled = before[f"{entry.entry_id}_dev_temp_signal"]
    er.async_get(hass).async_update_entity(disabled, disabled_by=er.RegistryEntryDisabler.USER)

    await _reload(hass, entry, merge=True)

    assert _device(hass, entry, "temp") is None
    assert _device(hass, entry, "heater").id == heater.id
    assert _entity_ids(hass, entry) == before
    moved = er.async_get(hass).async_get(disabled)
    assert moved.device_id == heater.id
    assert moved.disabled_by is er.RegistryEntryDisabler.USER

    await _reload(hass, entry, merge=False)

    restored = _device(hass, entry, "temp")
    assert (restored.id, restored.area_id, restored.name_by_user) == (temp.id, area.id, "Fühler")
    assert _entity_ids(hass, entry) == before
    assert er.async_get(hass).async_get(disabled).device_id == temp.id
    assert "Temperature" in _names(hass, restored)


async def test_start_without_cloud_keeps_devices_merged(hass, hass_storage, api):
    entry = _entry(hass, merge=True)
    await _setup(hass, entry)
    # Eigener Store, getrennt von den Tageszählern
    assert hass_storage[f"{DOMAIN}.{entry.entry_id}_merged_devices"]["data"] == {
        "temp": ["heater", "Shelly"], "meter": ["heater", "Shelly PM Mini"],
    }
    assert "merged_devices" not in entry.runtime_data._daily_state()
    api(cloud_ok=False)

    await _reload(hass, entry)

    assert _device(hass, entry, "temp") is None
    assert "Temperature (Shelly)" in _names(hass, _device(hass, entry, "heater"))


async def test_no_merge_without_cloud_extension(hass, hass_storage, api):
    entry = _entry(hass, merge=True, extension=False)
    await _setup(hass, entry)
    assert f"{DOMAIN}.{entry.entry_id}_merged_devices" not in hass_storage

    assert _device(hass, entry, "temp") is not None


async def test_foreign_entity_keeps_old_device(hass, api):
    """Hängt ein Helfer am Messgerät, bleibt das Gerät bestehen, ist aber löschbar."""
    entry = _entry(hass, merge=False)
    await _setup(hass, entry)
    temp = _device(hass, entry, "temp")
    other = MockConfigEntry(domain="template")
    other.add_to_hass(hass)
    helper = er.async_get(hass).async_get_or_create(
        "sensor", "template", "h", config_entry=other, device_id=temp.id
    )

    await _reload(hass, entry, merge=True)

    assert er.async_get(hass).async_get(helper.entity_id).device_id == temp.id
    old = _device(hass, entry, "temp")
    assert old is not None
    assert await async_remove_config_entry_device(hass, entry, old) is True
    heater = _device(hass, entry, "heater")
    assert await async_remove_config_entry_device(hass, entry, heater) is False


async def test_tag_change_applies_on_next_load(hass, api, aioclient_mock):
    entry = _entry(hass, merge=True)
    await _setup(hass, entry)
    coord = entry.runtime_data
    coord._known_merged = {}

    assert coord.main_device_id("temp") == "heater"
    coord.activate_merged_devices()
    assert coord.main_device_id("temp") == "temp"
