# coordinator.py
from __future__ import annotations

import logging
import time
from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Any, NoReturn

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api_client import (
    SolarmanagerApiError,
    SolarmanagerAuthError,
    SolarmanagerCloud,
    SolarmanagerLocal,
    SolarmanagerRateLimit,
)
from .const import (
    CLOUD_BASE,
    CONF_API_KEY,
    CONF_CLOUD_API_KEY,
    CONF_CLOUD_EXTENSION,
    CONF_EMAIL,
    CONF_GENERATOR_KWP,
    CONF_HOST,
    CONF_MERGE_TAGGED,
    CONF_MODE,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_SCHEME,
    CONF_SM_ID,
    DEFAULT_SCAN,
    DOMAIN,
    MODE_LOCAL,
    PLACEHOLDER_DEVICE_NAME,
)
from .forecast import (
    SLOT,
    PvForecast,
    SlotMeasurement,
    correction_factor,
    parse_forecast,
    slot_start,
)
from .grouping import MergedDevice, dump_merged, load_merged, merge_by_tag

_LOGGER = logging.getLogger(__name__)

# Geräte-Metadaten-Cache: /v3/users/{smId}/devices ist ein separater API-Call pro
# Refresh — nicht bei jedem 10s-Poll neu laden (Rate-Limit-Schonung). Nach
# PUTs wird gezielt via async_refresh_device_meta() aktualisiert.
META_TTL = 60  # Sekunden

# Tages-Statistiken (Cloud) höchstens alle 5 Minuten laden
STATS_TTL = 300  # Sekunden

# PV-Prognose (Cloud) ändert sich langsam — höchstens alle 30 Minuten laden
FORECAST_TTL = 1800  # Sekunden
# Anzahl Rohdaten-Einträge der Prognose, die in der Diagnose landen
FORECAST_SAMPLE_SIZE = 4

# Gateway-Details (Cloud) für die Generatorleistung — ändert sich praktisch nie
GATEWAY_INFO_TTL = 21600  # Sekunden (6 h)

# Prognose-Korrekturfaktor (gemessen ÷ prognostiziert, Stufe 1: nur beobachten).
# Startwerte, die sich im Echtbetrieb bewähren müssen.
CORRECTION_WINDOW = timedelta(hours=2)
CORRECTION_MIN_SLOTS = 3
CORRECTION_MIN_SECONDS = 720  # 80 % einer Viertelstunde gemessen
CORRECTION_MIN_SHARE = 0.05  # Prognose ≥ 5 % der Generatorleistung …
CORRECTION_MIN_POWER_W = 300.0  # … bzw. ≥ 300 W ohne bekannte Generatorleistung
CORRECTION_MIN_FACTOR = 0.1
CORRECTION_MAX_FACTOR = 3.0

# Persistenz der Tageszähler (überleben Neustart/Reload)
STORAGE_VERSION = 1
STORAGE_SAVE_DELAY = 60  # Sekunden

# Zusammengefasste Geräte: eigene Version, unabhängig von Migrationen der Tageszähler
MERGED_STORAGE_VERSION = 1

# Geräte-Tageszähler: der Stream liefert unter iWhTotal/eWhTotal kumulative
# Zählerstände, keine Tageswerte. Daraus werden Tageswerte abgeleitet, die um
# Mitternacht wieder bei 0 starten (Quellfeld → abgeleitetes Feld).
DEVICE_DAILY_KEYS = {
    "iWhTotal": "iWhToday",
    "eWhTotal": "eWhToday",
}

# Plausibilitätsgrenze für den Zuwachs eines Geräte-Zählers zwischen zwei Polls.
# Meldet der Stream einmalig 0 (Gerät getrennt, Gateway-Hickup) und danach wieder
# den echten Gesamtstand, sähe das sonst wie ein Verbrauch in Höhe des kompletten
# Lebenszählers aus — HA schreibt so einen Sprung als Tagesverbrauch in die
# Langzeitstatistik. Mehr als DEVICE_MAX_POWER_W über die verstrichene Zeit kann
# kein Hausgerät umsetzen, solche Sprünge werden daher verworfen.
DEVICE_MAX_POWER_W = 50_000.0
# Obergrenze der für die Plausibilitätsprüfung angerechneten Lücke: Nach einem
# Neustart oder Ausfall wird der real angefallene Verbrauch nachgezählt (der
# Zählerstand weiß ihn ja), aber nicht unbegrenzt — sonst wäre die Grenze nach
# einer langen Lücke wirkungslos.
DEVICE_MAX_GAP_S = 6 * 3600

# Alle laut Swagger (BatteryModeAndSettingsSchema) gültigen Felder des
# PUT /v2/control/battery/{sensorId}. Das Schema hat kein required-Feld, aber
# Defaults auf fast allen Feldern; fehlende Keys werden serverseitig mit dem
# Default überschrieben. Daher immer das vollständige Settings-Objekt senden
# (read-modify-write), damit kein nicht-geändertes Feld zurückgesetzt wird.
BATTERY_PUT_FIELDS = frozenset({
    "batteryMode",
    "batteryManualMode",
    "maxChargePower",
    "maxDischargePower",
    "upperSocLimit",
    "lowerSocLimit",
    "powerCharge",
    "powerDischarge",
    "dischargeSocLimit",
    "morningSocLimit",
    "chargingSocLimit",
    "peakShavingSocDischargeLimit",
    "peakShavingSocMaxLimit",
    "peakShavingMaxGridPower",
    "peakShavingRechargePower",
    "tariffPriceLimit",
    "tariffPriceMode",
    "tariffAbsoluteChargeLimit",
    "tariffAbsoluteDischargeLimit",
    "tariffPercentageChargeLimit",
    "tariffPercentageDischargeLimit",
    "tariffOffsetChargeLimit",
    "tariffOffsetDischargeLimit",
    "tariffDischargeSocLimit",
    "tariffPriceLimitSocMax",
    "tariffPriceLimitSocMin",
    "tariffPriceLimitForecast",
    "standardStandaloneAllowed",
    "standardLowerSocLimit",
    "standardUpperSocLimit",
})


def daily_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Store für die persistierten Tageszähler eines Config-Entries."""
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}_daily")


def merged_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, list[str]]]:
    """Store für die per Tag zusammengefassten Geräte eines Config-Entries."""
    return Store(hass, MERGED_STORAGE_VERSION, f"{DOMAIN}.{entry_id}_merged_devices")


def compute_surplus_w(data: dict[str, Any] | None) -> float | None:
    """PV-Überschuss (W) = PV-Leistung - Hausverbrauch - Batterie-Leistung.

    None, wenn pW oder cW (noch) nicht vorliegen — fehlende Daten sollen nicht
    stillschweigend als 0 gewertet werden. batW ist selbst schon optional
    abgeleitet (siehe _async_update_data) und wird bei Fehlen als 0 behandelt.
    """
    d = data or {}
    p_w = d.get("pW")
    c_w = d.get("cW")
    if p_w is None or c_w is None:
        return None
    return p_w - c_w - (d.get("batW") or 0.0)


def site_id_from_data(data: Mapping[str, Any]) -> str:
    """Kennung der Anlage je Modus: Host (lokal) bzw. smId (Cloud).

    Nur noch Anzeige (Seriennummer des Site-Geräts) und Migration -- der
    Geräte-Identifier hängt seit Config-Entry-Version 1.2 an der entry_id.
    """
    if data.get(CONF_MODE) == MODE_LOCAL:
        return data[CONF_HOST]
    return data.get(CONF_SM_ID, "unknown")


def cloud_extension_enabled(entry: ConfigEntry) -> bool:
    """Lokaler Eintrag mit eingeschalteter Cloud-Ergänzung und vollständigen Zugangsdaten."""
    return (
        entry.data.get(CONF_MODE) == MODE_LOCAL
        and bool(entry.options.get(CONF_CLOUD_EXTENSION))
        and bool(entry.data.get(CONF_SM_ID))
        and bool(entry.data.get(CONF_CLOUD_API_KEY))
    )


def cloud_extension_issue_id(entry: ConfigEntry) -> str:
    return f"cloud_extension_auth_{entry.entry_id}"


def _parse_device_items(raw: Any) -> dict[str, dict]:
    """Geräteliste (Cloud /v3/users/{smId}/devices oder normalisiert lokal /v2/devices) → Meta je _id.

    Name: "name" (lokal) → "tag" (v3, vom Nutzer vergeben) → "carName" (Fahrzeuge).
    Fehlt alles, ist der Name nur ein Ersatz aus Modell bzw. Typ und als
    `name_is_fallback` markiert — siehe get_device_name().
    """
    meta: dict[str, dict] = {}
    for d in raw if isinstance(raw, list) else []:
        if not isinstance(d, dict):
            continue
        dev_id = str(d.get("_id") or "")
        if not dev_id:
            continue
        typ = d.get("type") or None
        friendly = d.get("name") or d.get("tag") or d.get("carName") or None
        meta[dev_id] = {
            "name": friendly or d.get("deviceKey") or typ,
            "name_is_fallback": not friendly,
            "type": typ,
            "raw": d,
        }
    return meta


def resolve_coordinator_for_device(hass: HomeAssistant, device_id: str) -> "SolarmanagerCoordinator":
    """Zur Device-ID eines Trigger/Condition-Targets den geladenen Coordinator auflösen.

    Genutzt von trigger.py/condition.py: Nutzer wählt in der Automation-UI ein
    Solarmanager-Gerät (Site oder Kind-Gerät), wir brauchen den Coordinator des
    zugehörigen, geladenen Config-Entries.
    """
    device = dr.async_get(hass).async_get(device_id)
    if device is None:
        raise HomeAssistantError(f"Solarmanager: unknown device_id {device_id}")

    # Ab HA 2026.8 gibt es DeviceEntry.config_entry_id (Singular); das alte
    # config_entries-Set ist nur noch ein deprecated Shim (Removal 2027.8).
    # Mindestversion dieser Integration ist 2026.9.
    entry = hass.config_entries.async_get_entry(device.config_entry_id or "")
    if entry is not None and entry.domain == DOMAIN:
        coord = getattr(entry, "runtime_data", None)
        if isinstance(coord, SolarmanagerCoordinator):
            return coord
    raise HomeAssistantError(f"Solarmanager: device {device_id} has no loaded config entry")


class SolarmanagerCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator, der den v3-Stream pollt, Daten normalisiert und Geräte-Metadaten cached (aus /v3/users/{smId}/devices)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry):
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN)
            ),
        )
        self.entry = entry
        self.is_local: bool = entry.data.get(CONF_MODE) == MODE_LOCAL
        # Lese-Client: Stream (Cloud) bzw. /v2/point (lokal)
        self.client: SolarmanagerCloud | SolarmanagerLocal | None = None
        # Cloud-Client für Schreibbefehle und reine Cloud-Daten (Geräte-
        # Einstellungen, Prognose, kWp). Im Cloud-Modus dasselbe Objekt wie
        # self.client, lokal nur mit Cloud-Ergänzung, sonst None.
        self.cloud: SolarmanagerCloud | None = None
        self.is_cloud_extension: bool = cloud_extension_enabled(entry)
        # Letzte Geräteliste aus der Cloud (Hybrid): bleibt bei Cloud-Fehlern stehen
        self._cloud_meta: dict[str, dict] = {}
        self._cloud_auth_issue = False

        # Registry-ID des Site-Geräts; von async_setup_entry gesetzt, bevor die
        # Plattformen geladen werden. child_device_info() verknüpft die Kind-Geräte
        # darüber mit der Site (via_device_id, ab HA 2026.8).
        self.site_device_id: str | None = None

        # Cache für Geräte-Metadaten: exakt per _id
        self.device_meta: dict[str, dict] = {}
        self._meta_last: float = 0.0

        # Messgeräte, die in einem anderen Gerät aufgehen (grouping.py).
        # `merged_devices` gilt für die Laufzeit des Entries und wird beim Setup
        # festgelegt; `_known_merged` ist der letzte aus der Cloud bekannte Stand
        # (persistiert, damit ein Start ohne Cloud die Geräte nicht wieder trennt).
        self.merged_devices: dict[str, MergedDevice] = {}
        self._known_merged: dict[str, MergedDevice] = {}
        self._merged_store = merged_store(hass, entry.entry_id)

        # Tages-Statistiken (production, consumption, …) — nur Cloud
        self._stats_data: dict[str, Any] = {}
        self._stats_last: float = 0.0
        self._stats_date: str = ""

        # PV-Prognose (nur Cloud). Bewusst nicht in coordinator.data: Die
        # Zeitreihe ist groß und ändert sich nur alle FORECAST_TTL Sekunden.
        # Bei einem Fehler bleibt der letzte gültige Stand erhalten.
        self.forecast: PvForecast | None = None
        self._forecast_last: float = 0.0
        self._forecast_fetched_at: str | None = None
        self._forecast_raw_sample: list[Any] = []

        # Generatorleistung laut Solar Manager (settings.kWp, nur Cloud)
        self._api_kwp: float | None = None
        self._gateway_last: float = 0.0

        # Prognose-Korrekturfaktor (nur Cloud): Messung je Viertelstunde des Tages
        self._corr_slots: dict[datetime, SlotMeasurement] = {}
        self._corr_day: str = ""
        self._corr_t: float = 0.0

        # Tages-Netzenergie (nur Cloud): Riemann-Integration von iW/eW.
        # Ersetzt die fehlerhafte REST-Ableitung consumption - selfConsumption
        # bei Batterie-Nachtentladung (#25). Lokaler Modus ist nicht betroffen,
        # dort übernehmen bereits _local_grid_import_wh/_local_grid_export_wh
        # dieselbe Aufgabe.
        self._cloud_grid_import_wh: float = 0.0
        self._cloud_grid_export_wh: float = 0.0
        self._cloud_grid_day: str = ""
        self._cloud_grid_t: float = 0.0

        # Tages-Energie (Lokal): Riemann-Integration von pW/cW/iW/eW
        self._local_production_wh: float = 0.0
        self._local_consumption_wh: float = 0.0
        self._local_grid_import_wh: float = 0.0
        self._local_grid_export_wh: float = 0.0
        self._local_day: str = ""
        self._local_t: float = 0.0

        # Tages-Batterieenergie (beide Modi): Summierung der bcWh/bdWh-Intervallwerte
        self._bat_charge_wh: float = 0.0
        self._bat_discharge_wh: float = 0.0
        self._bat_day: str = ""
        self._bat_last_t: Any = None  # Stream-Timestamp des zuletzt summierten Punkts

        # Geräte-Tageszähler je "{dev_id}:{feld}": zuletzt gesehener Zählerstand
        # ("total") und die daraus seit Mitternacht summierte Energie ("today")
        self._dev_daily: dict[str, dict[str, float | None]] = {}
        self._dev_day: str = ""
        self._dev_t: float = 0.0

        # Persistenz der Tageszähler (Neustart/Reload mitten am Tag)
        self._store = daily_store(hass, entry.entry_id)
        self._store_loaded = False
        self._save_pending = False
        self._closed = False

    @property
    def site_id(self) -> str:
        return site_id_from_data(self.entry.data)

    @property
    def has_cloud(self) -> bool:
        """Cloud verfügbar: Cloud-Modus oder lokal mit Cloud-Ergänzung.

        Steht schon vor dem ersten Refresh fest — die Plattformen entscheiden
        damit beim Setup, ob sie Steuer- und Prognose-Entitäten anlegen.
        """
        return not self.is_local or self.is_cloud_extension

    @property
    def can_write(self) -> bool:
        """Schreibbefehle möglich — sie laufen immer über die Cloud."""
        return self.has_cloud

    async def _async_setup(self) -> None:
        if self.client:
            return
        session = async_get_clientsession(self.hass)
        if self.is_local:
            self.client = SolarmanagerLocal(
                self.entry.data[CONF_HOST],
                session,
                scheme=self.entry.data.get(CONF_SCHEME, "http"),
                api_key=self.entry.data.get(CONF_API_KEY),
            )
            if self.is_cloud_extension:
                # Kein expliziter Login: _authed_request tauscht den API-Key beim
                # ersten Bedarf. So bremst eine gestörte Cloud den lokalen Start nicht.
                self.cloud = SolarmanagerCloud(
                    session,
                    base=CLOUD_BASE,
                    email="",
                    password="",
                    sm_id=self.entry.data[CONF_SM_ID],
                    api_key=self.entry.data[CONF_CLOUD_API_KEY],
                )
        else:
            self.client = SolarmanagerCloud(
                session,
                base=CLOUD_BASE,
                email=self.entry.data[CONF_EMAIL],
                password=self.entry.data[CONF_PASSWORD],
                sm_id=self.entry.data[CONF_SM_ID],
                api_key=self.entry.data.get(CONF_API_KEY),
            )
            self.cloud = self.client
            # _async_setup wird vom Coordinator-Framework außerhalb von
            # _async_update_data aufgerufen — dessen Exception-Mapping greift
            # hier nicht. Ohne Mapping landet ein Auth-Fehler beim Login im
            # generischen Framework-Handler und löst nie den Reauth-Flow aus.
            try:
                await self.client.login()
            except (SolarmanagerAuthError, SolarmanagerRateLimit, SolarmanagerApiError) as err:
                self._raise_mapped_client_error(err)
        await self._async_restore_daily()
        if self._merge_enabled:
            self._known_merged = load_merged(await self._merged_store.async_load())
        await self._load_device_meta()

    # -------------------- Persistenz Tageszähler --------------------

    async def _async_restore_daily(self) -> None:
        """Gespeicherte Tageszähler laden, wenn sie vom heutigen Tag stammen."""
        if self._store_loaded:
            return
        self._store_loaded = True
        stored = await self._store.async_load() or {}
        today = dt_util.now().strftime("%Y-%m-%d")
        if stored.get("local_day") == today:
            self._local_day = today
            self._local_production_wh = float(stored.get("local_production_wh", 0.0))
            self._local_consumption_wh = float(stored.get("local_consumption_wh", 0.0))
            self._local_grid_import_wh = float(stored.get("local_grid_import_wh", 0.0))
            self._local_grid_export_wh = float(stored.get("local_grid_export_wh", 0.0))
            # _local_t bleibt 0 → die Lücke seit dem Neustart wird nicht integriert
        if stored.get("cloud_grid_day") == today:
            self._cloud_grid_day = today
            self._cloud_grid_import_wh = float(stored.get("cloud_grid_import_wh", 0.0))
            self._cloud_grid_export_wh = float(stored.get("cloud_grid_export_wh", 0.0))
            # _cloud_grid_t bleibt 0 → die Lücke seit dem Neustart wird nicht integriert
        if stored.get("bat_day") == today:
            self._bat_day = today
            self._bat_charge_wh = float(stored.get("bat_charge_wh", 0.0))
            self._bat_discharge_wh = float(stored.get("bat_discharge_wh", 0.0))
            self._bat_last_t = stored.get("bat_last_t")
        if stored.get("dev_day") == today:
            self._dev_day = today
            daily: dict[str, dict[str, float | None]] = {}
            for key, value in (stored.get("dev_daily") or {}).items():
                if not isinstance(value, dict):
                    continue
                try:
                    total = value.get("total")
                    daily[str(key)] = {
                        "total": None if total is None else float(total),
                        "today": float(value.get("today", 0.0)),
                    }
                except (TypeError, ValueError):
                    continue
            self._dev_daily = daily
            try:
                self._dev_t = float(stored.get("dev_t") or 0.0)
            except (TypeError, ValueError):
                self._dev_t = 0.0
        if stored.get("corr_day") == today:
            self._corr_day = today
            slots: dict[datetime, SlotMeasurement] = {}
            for key, value in (stored.get("corr_slots") or {}).items():
                try:
                    start = datetime.fromisoformat(key)
                    actual, forecast, seconds = (float(v) for v in value)
                except (TypeError, ValueError):
                    continue
                slots[start] = SlotMeasurement(actual, forecast, seconds)
            self._corr_slots = slots
            # _corr_t bleibt 0 → die Lücke seit dem Neustart zählt nicht als Messzeit

    def _daily_state(self) -> dict[str, Any]:
        return {
            "local_day": self._local_day,
            "local_production_wh": self._local_production_wh,
            "local_consumption_wh": self._local_consumption_wh,
            "local_grid_import_wh": self._local_grid_import_wh,
            "local_grid_export_wh": self._local_grid_export_wh,
            "cloud_grid_day": self._cloud_grid_day,
            "cloud_grid_import_wh": self._cloud_grid_import_wh,
            "cloud_grid_export_wh": self._cloud_grid_export_wh,
            "bat_day": self._bat_day,
            "bat_charge_wh": self._bat_charge_wh,
            "bat_discharge_wh": self._bat_discharge_wh,
            "bat_last_t": self._bat_last_t,
            "dev_day": self._dev_day,
            "dev_daily": self._dev_daily,
            "dev_t": self._dev_t,
            "corr_day": self._corr_day,
            "corr_slots": {
                start.isoformat(): [s.actual_wh, s.forecast_wh, s.seconds]
                for start, s in self._corr_slots.items()
            },
        }

    def _schedule_save(self) -> None:
        """Tageszähler spätestens nach STORAGE_SAVE_DELAY speichern.

        async_delay_save() schiebt einen offenen Termin bei jedem Aufruf weiter
        hinaus. Da öfter abgefragt als gespeichert wird, käme das Speichern sonst
        nie an die Reihe — darum nur neu planen, wenn kein Termin offen ist.
        """
        if self._closed or self._save_pending:
            return
        self._save_pending = True
        self._store.async_delay_save(self._state_to_save, STORAGE_SAVE_DELAY)

    def _state_to_save(self) -> dict[str, Any]:
        """Vom Store erst beim Schreiben aufgerufen — liefert den dann aktuellen Stand."""
        self._save_pending = False
        return self._daily_state()

    async def async_close(self) -> None:
        """Beim Entladen sofort speichern; danach schreibt diese Instanz nichts mehr.

        Eine noch laufende Abfrage würde sonst später den Stand der neu
        geladenen Instanz mit alten Werten überschreiben.
        """
        self._closed = True
        await self._store.async_save(self._daily_state())

    # -------------------- Prognose-Korrekturfaktor --------------------

    def _apply_correction_slots(
        self, p_w: float | None, today: str, now_t: float, max_gap_s: float
    ) -> None:
        """PV-Leistung je Viertelstunde integrieren und die Prognose-Energie dazu merken.

        Grundlage für den Korrekturfaktor (gemessen ÷ prognostiziert). Ohne
        Prognose oder pW wird nur die Zeit weitergeschoben; eine Lücke über
        max_gap_s (Neustart, Ausfall) zählt nicht als Messzeit.
        """
        if today != self._corr_day:
            self._corr_slots = {}
            self._corr_day = today
            self._corr_t = 0.0
        last_t, self._corr_t = self._corr_t, now_t
        if self.forecast is None or p_w is None or last_t <= 0:
            return
        dt_s = now_t - last_t
        if not 0 < dt_s <= max_gap_s:
            return
        start = slot_start(dt_util.utc_from_timestamp(now_t))
        slot = self._corr_slots.setdefault(start, SlotMeasurement())
        slot.actual_wh += p_w * dt_s / 3600
        slot.seconds += dt_s
        slot.forecast_wh = self.forecast.energy_between(start, start + SLOT)

    def _correction(self, since: datetime) -> tuple[float | None, int]:
        now = dt_util.utcnow()
        min_power_w = self.generator_share_w(CORRECTION_MIN_SHARE * 100) or CORRECTION_MIN_POWER_W
        return correction_factor(
            self._corr_slots,
            since=since,
            until=now,
            min_forecast_wh=min_power_w * SLOT.total_seconds() / 3600,
            min_seconds=CORRECTION_MIN_SECONDS,
            min_slots=CORRECTION_MIN_SLOTS,
            lo=CORRECTION_MIN_FACTOR,
            hi=CORRECTION_MAX_FACTOR,
        )

    @property
    def forecast_correction(self) -> tuple[float | None, int]:
        """(Faktor, Anzahl Slots) über die letzten CORRECTION_WINDOW."""
        return self._correction(dt_util.utcnow() - CORRECTION_WINDOW)

    @property
    def forecast_correction_day(self) -> tuple[float | None, int]:
        """(Faktor, Anzahl Slots) seit Mitternacht (lokal)."""
        return self._correction(dt_util.start_of_local_day())

    def correction_window_energy(self) -> tuple[float, float]:
        """(gemessen, prognostiziert) in Wh über alle Slots im Fenster — für Attribute."""
        since = dt_util.utcnow() - CORRECTION_WINDOW
        until = dt_util.utcnow()
        actual = forecast = 0.0
        for start, slot in self._corr_slots.items():
            if since <= start and start + SLOT <= until:
                actual += slot.actual_wh
                forecast += slot.forecast_wh
        return actual, forecast

    # -------------------- Geräte-Tageszähler --------------------

    def _apply_device_daily(
        self, devices: list[dict[str, Any]], today: str, now_t: float
    ) -> None:
        """Tageswerte aus den kumulativen Geräte-Zählern ableiten.

        iWhTotal/eWhTotal laufen über Tage hinweg weiter. Summiert werden daher
        die Zuwächse zwischen zwei Polls; um Mitternacht startet die Summe wieder
        bei 0. Nicht plausible Sprünge zählen nicht mit, es wird nur der
        Referenzstand nachgezogen:

        - Zuwachs negativ → Zählerreset im Gerät oder ein Ausreißer nach unten
        - Zuwachs größer als DEVICE_MAX_POWER_W über die verstrichene Zeit →
          Rücksprung auf den Gesamtstand nach einem Ausreißer (sonst landet der
          komplette Lebenszähler als Tagesverbrauch in der Statistik)
        """
        if today != self._dev_day:
            self._dev_day = today
            for state in self._dev_daily.values():
                state["today"] = 0.0
        interval_s = (
            self.update_interval.total_seconds()
            if self.update_interval
            else DEFAULT_SCAN
        )
        # Gegen die real verstrichene Zeit prüfen, damit ein verzögerter Poll oder
        # eine Lücke durch Neustart/Ausfall den echten Zuwachs nicht verwirft
        elapsed = now_t - self._dev_t if self._dev_t > 0 else interval_s
        elapsed = min(max(elapsed, 3 * interval_s, 30.0), DEVICE_MAX_GAP_S)
        max_delta = DEVICE_MAX_POWER_W * elapsed / 3600
        self._dev_t = now_t
        for dev in devices:
            if not isinstance(dev, dict):
                continue
            dev_id = str(dev.get("_id") or "")
            if not dev_id:
                continue
            for src, dst in DEVICE_DAILY_KEYS.items():
                if src not in dev:
                    continue
                try:
                    total = float(dev[src])
                except (TypeError, ValueError):
                    continue
                state = self._dev_daily.setdefault(
                    f"{dev_id}:{src}", {"total": None, "today": 0.0}
                )
                last = state["total"]
                if last is not None:
                    delta = total - last
                    if 0.0 <= delta <= max_delta:
                        state["today"] = (state["today"] or 0.0) + delta
                    else:
                        _LOGGER.debug(
                            "Ignoring implausible %s step for device %s: %s -> %s",
                            src,
                            dev_id,
                            last,
                            total,
                        )
                state["total"] = total
                dev[dst] = round(state["today"] or 0.0, 3)

    # -------------------- Geräte-Metadaten --------------------

    async def _load_device_meta(self) -> None:
        """Geräte-Metadaten aus /v3/users/{smId}/devices (Cloud) oder /v2/devices (Lokal) laden.

        Lokal mit Cloud-Ergänzung: Die lokale Liste bestimmt, welche Geräte es
        gibt, samt Name und Typ (keine Umbenennungen gegenüber dem rein lokalen
        Modus). Aus der Cloud kommt je Gerät das raw-Objekt mit `data` — die
        Istwerte der Steuer-Entitäten. Fällt die Cloud aus, bleibt deren
        letzter Stand stehen.
        """
        if not self.client:
            return
        # Auch bei Fehlern erst nach META_TTL erneut versuchen — sonst feuert
        # bei API-Störung jeder Poll einen zusätzlichen fehlschlagenden Request.
        self._meta_last = time.time()
        try:
            meta = _parse_device_items(await self.client.list_devices())
        except Exception as e:
            _LOGGER.debug("Could not fetch device metadata from info/devices: %s", e)
            return
        if self.is_cloud_extension and self.cloud is not None:
            try:
                self._cloud_meta = _parse_device_items(
                    await self._cloud_call(self.cloud.list_devices())
                )
            except Exception as e:
                _LOGGER.debug("Could not fetch device settings from cloud: %s", e)
            for dev_id, entry in meta.items():
                cloud_entry = self._cloud_meta.get(dev_id)
                if cloud_entry is not None:
                    entry["raw"] = cloud_entry["raw"]
        self.device_meta = meta
        await self._update_known_merged(meta)
        _LOGGER.debug("Loaded %d device metadata entries (info/devices)", len(self.device_meta))

    @property
    def _merge_enabled(self) -> bool:
        """Tags gibt es nur in der Cloud — ohne sie wirkt die Option nicht."""
        return self.has_cloud and bool(self.entry.options.get(CONF_MERGE_TAGGED))

    async def _update_known_merged(self, meta: dict[str, dict]) -> None:
        """Zuordnung aus den Tags neu bestimmen und bei Änderung speichern."""
        # Im Hybrid ohne bisherige Cloud-Antwort wäre „kein Tag“ falsch — dann
        # gilt weiter der gespeicherte Stand.
        if not self._merge_enabled or (self.is_local and not self._cloud_meta):
            return
        merged = merge_by_tag(meta)
        if merged != self._known_merged:
            self._known_merged = merged
            await self._merged_store.async_save(dump_merged(merged))

    def activate_merged_devices(self) -> None:
        """Zusammenfassung nach Tag für diese Laufzeit festlegen (einmal beim Setup).

        Tag-Änderungen wirken bewusst erst beim nächsten Laden: HA ordnet
        bestehende Entitäten nur beim Hinzufügen einem Gerät zu.
        """
        self.merged_devices = {
            dev_id: merged
            for dev_id, merged in self._known_merged.items()
            # Hauptgerät inzwischen entfernt (Stand aus dem Store) → nicht zuordnen.
            # Ohne Geräteliste (API-Fehler) lässt sich das nicht prüfen.
            if not self.device_meta or merged.main_id in self.device_meta
        }

    def main_device_id(self, dev_id: str) -> str:
        """ID des Geräts, unter dem die Entitäten von ``dev_id`` in HA erscheinen."""
        merged = self.merged_devices.get(dev_id)
        return merged.main_id if merged else dev_id

    async def _cloud_call(self, awaitable: Any) -> Any:
        """Cloud-Aufruf ausführen; im Hybrid ein ungültiger API-Key → Reparatur-Meldung.

        Im lokalen Modus darf ein Cloud-Fehler nie den Eintrag stoppen (kein
        ConfigEntryAuthFailed) — die lokalen Werte laufen weiter. Die Meldung
        verschwindet beim nächsten erfolgreichen Cloud-Aufruf.
        """
        try:
            result = await awaitable
        except SolarmanagerAuthError:
            if self.is_cloud_extension and not self._cloud_auth_issue:
                self._cloud_auth_issue = True
                ir.async_create_issue(
                    self.hass,
                    DOMAIN,
                    cloud_extension_issue_id(self.entry),
                    is_fixable=False,
                    severity=ir.IssueSeverity.WARNING,
                    translation_key="cloud_extension_auth",
                )
            raise
        if self._cloud_auth_issue:
            self._cloud_auth_issue = False
            ir.async_delete_issue(self.hass, DOMAIN, cloud_extension_issue_id(self.entry))
        return result

    async def async_cloud_put(self, method: str, dev_id: str, payload: dict[str, Any]) -> None:
        """Schreibbefehl über die Cloud senden und die Geräte-Einstellungen neu laden.

        Einziger Schreibweg für Select, Number, Datetime und die Batterie —
        im Cloud-Modus wie lokal mit Cloud-Ergänzung.
        """
        if self.cloud is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="cloud_not_enabled",
            )
        try:
            await self._cloud_call(getattr(self.cloud, method)(dev_id, payload))
        except (SolarmanagerAuthError, SolarmanagerRateLimit, SolarmanagerApiError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="cloud_write_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        await self.async_refresh_device_meta()

    def get_device_name(self, dev_id: str) -> str | None:
        """Freundlichen Namen für ein Gerät liefern (exaktes Mapping via _id).

        Geräte ohne eigenen Namen (weder Tag noch carName, z. B. Wechselrichter,
        Smart Meter) behalten ihren bereits registrierten Gerätenamen. Der
        Ersatzname wurde bis 1.15 aus v1-Feldern gebildet ("Inverter (Fronius …)")
        und soll sich durch die Umstellung auf v3 nicht ändern. Platzhalter aus
        einem Start ohne Metadaten werden dabei nicht festgeschrieben.
        """
        m = self.device_meta.get(str(dev_id))
        if not m:
            return None
        if m.get("name_is_fallback"):
            device = dr.async_get(self.hass).async_get_device_by_identifier(
                (DOMAIN, f"device_{dev_id}"), self.entry.entry_id
            )
            if device and device.name and not device.name.startswith(PLACEHOLDER_DEVICE_NAME):
                return device.name
        return m.get("name")

    async def async_put_battery_merged(self, dev_id: str, changes: dict[str, Any]) -> None:
        """Batterie-Settings als vollständiges Objekt schreiben (read-modify-write).

        Liest die aktuellen Settings aus den gecachten Metadaten, überlagert die
        geänderten Felder und sendet das komplette Objekt. So setzt das Backend
        keine nicht-gesendeten Felder auf ihre Defaults zurück (siehe
        BATTERY_PUT_FIELDS).
        """
        raw_data = (self.device_meta.get(str(dev_id)) or {}).get("raw", {}).get("data", {}) or {}
        payload = {k: raw_data[k] for k in BATTERY_PUT_FIELDS if k in raw_data}
        if not payload:
            # Ohne gecachte Settings würde das Backend alle nicht gesendeten
            # Felder auf Defaults zurücksetzen — dann lieber gar nicht schreiben.
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="battery_settings_not_loaded",
            )
        payload.update(changes)
        await self.async_cloud_put("put_battery_settings", dev_id, payload)

    async def async_refresh_device_meta(self) -> None:
        """Meta sofort neu laden (z. B. nach einem PUT), dann Update anstoßen."""
        await self._load_device_meta()
        await self.async_request_refresh()

    async def _load_gateway_stats(self) -> None:
        """Tages-Statistiken via GET /v1/statistics/gateways/{smId} laden (alle 5 min)."""
        if not self.client:
            return
        # Auch bei Fehlern erst nach STATS_TTL erneut versuchen (Rate-Limit-Schonung)
        self._stats_last = time.time()
        try:
            now = dt_util.now()
            today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            from_dt = dt_util.as_utc(today_start).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            to_dt = dt_util.as_utc(now).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            data = await self.client.get_gateway_statistics(from_dt, to_dt, "high")
            self._stats_data = data
            _LOGGER.debug("Gateway stats loaded: %s", data)
        except Exception as e:
            _LOGGER.debug("Could not fetch gateway statistics: %s", e)

    async def _load_gateway_info(self) -> None:
        """Generatorleistung via GET /v1/info/gateway/{smId} → settings.kWp laden (alle 6 h)."""
        if self.cloud is None:
            return
        # Auch bei Fehlern erst nach GATEWAY_INFO_TTL erneut versuchen
        self._gateway_last = time.time()
        try:
            info = await self._cloud_call(self.cloud.get_gateway_info())
            settings = info.get("settings") if isinstance(info, dict) else None
            kwp = (settings or {}).get("kWp") if isinstance(settings, dict) else None
            try:
                value = float(kwp) if kwp is not None else None
            except (TypeError, ValueError):
                value = None
            # 0 ist der Default in Solar Manager, wenn nichts erfasst wurde
            self._api_kwp = value if value is not None and value > 0 else None
            _LOGGER.debug("Gateway info loaded: kWp=%s", kwp)
        except Exception as e:
            _LOGGER.debug("Could not fetch gateway info: %s", e)

    def _option_kwp(self) -> float | None:
        """Generatorleistung aus den Optionen; leer oder 0 heißt: nicht gesetzt."""
        try:
            value = float(self.entry.options.get(CONF_GENERATOR_KWP) or 0)
        except (TypeError, ValueError):
            return None
        return value if value > 0 else None

    @property
    def api_kwp(self) -> float | None:
        """Generatorleistung laut Solar Manager (settings.kWp), None wenn unbekannt."""
        return self._api_kwp

    @property
    def generator_kwp(self) -> float | None:
        """Generatorleistung (kWp): Option vor Solar-Manager-Wert, sonst None."""
        option = self._option_kwp()
        return option if option is not None else self._api_kwp

    @property
    def generator_kwp_source(self) -> str | None:
        """Herkunft von generator_kwp: 'option', 'solar_manager' oder None."""
        if self._option_kwp() is not None:
            return "option"
        return "solar_manager" if self._api_kwp is not None else None

    def generator_share_w(self, percent: float) -> float | None:
        """Leistung (W), die ``percent`` % der Generatorleistung entspricht."""
        kwp = self.generator_kwp
        return None if kwp is None else kwp * 1000 * percent / 100

    async def _load_forecast(self) -> None:
        """PV-Prognose via GET /v3/users/{smId}/data/forecast laden (alle 30 min)."""
        if self.cloud is None:
            return
        # Auch bei Fehlern erst nach FORECAST_TTL erneut versuchen (Rate-Limit-Schonung)
        self._forecast_last = time.time()
        try:
            payload = await self._cloud_call(self.cloud.get_forecast())
            entries = payload.get("data") if isinstance(payload, dict) else payload
            if isinstance(entries, list):
                self._forecast_raw_sample = entries[:FORECAST_SAMPLE_SIZE]
            forecast = parse_forecast(payload)
            if forecast is None:
                _LOGGER.debug("Forecast response without usable data: %s", payload)
                return
            # Vergangene Intervalle des heutigen Tages aus dem letzten Abruf behalten
            self.forecast = forecast.merged_with(self.forecast, dt_util.start_of_local_day())
            self._forecast_fetched_at = dt_util.utcnow().isoformat()
            _LOGGER.debug(
                "Forecast loaded: %d points (%s – %s)",
                len(forecast.points),
                forecast.first_start,
                forecast.last_end,
            )
        except Exception as e:
            _LOGGER.debug("Could not fetch forecast: %s", e)

    def _raise_mapped_client_error(self, err: Exception) -> NoReturn:
        """Client-Exception auf ConfigEntryAuthFailed/UpdateFailed mappen.

        Einzige Stelle für dieses Mapping — wird sowohl beim Setup-Login
        (_async_setup) als auch im Update-Pfad (_async_update_data) gebraucht.
        """
        if isinstance(err, SolarmanagerAuthError):
            raise ConfigEntryAuthFailed(str(err)) from err
        if self.last_update_success:
            _LOGGER.warning("Solarmanager not available: %s", err)
        raise UpdateFailed(str(err)) from err

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            await self._async_setup()
            assert self.client is not None

            if self.is_local:
                assert isinstance(self.client, SolarmanagerLocal)
                raw = await self.client.get_point()
            else:
                assert isinstance(self.client, SolarmanagerCloud)
                raw = await self.client.stream_user_v3()

            def _num(x):
                try:
                    return float(x) if x is not None else None
                except Exception:
                    return None

            def _to_int(x) -> int:
                try:
                    return int(x)
                except Exception:
                    return 0

            data: dict[str, Any] = {
                "t": raw.get("t"),
                "iv": _to_int(raw.get("iv", 0)),
                # Leistungen (W)
                "pW": _num(raw.get("pW")),   # PV
                "cW": _num(raw.get("cW")),   # Verbrauch
                "bcW": _num(raw.get("bcW")), # Batterie Laden +
                "bdW": _num(raw.get("bdW")), # Batterie Entladen +
                "iW": _num(raw.get("iW")),   # Netz Import +
                "eW": _num(raw.get("eW")),   # Netz Export +
                # Energie-Intervallwerte (Wh) aus dem Stream
                "pWh": _num(raw.get("pWh")),
                "cWh": _num(raw.get("cWh")),
                "iWh": _num(raw.get("iWh")),
                "eWh": _num(raw.get("eWh")),
                "bcWh": _num(raw.get("bcWh")),
                "bdWh": _num(raw.get("bdWh")),
                # Batterie
                "soc": _num(raw.get("soc")),
                # Geräte-Liste (aus dem Stream, IDs = _id → matchen exakt info/devices._id)
                "devices": raw.get("devices") or [],
            }

            # Abgeleitet: Batterie-Leistung (Laden +, Entladen -)
            if data["bcW"] is not None or data["bdW"] is not None:
                bc = data["bcW"] or 0.0
                bd = data["bdW"] or 0.0
                data["batW"] = bc - bd
            else:
                data["batW"] = None

            # Abgeleitet: Netzleistung (Import +, Export -)
            if data["iW"] is not None or data["eW"] is not None:
                # Cloud: iW/eW direkt vom API
                im = data["iW"] or 0.0
                ex = data["eW"] or 0.0
                data["gridW"] = im - ex
            elif self.is_local:
                # Lokal: iW/eW nicht in API → Energiebilanz
                grid = round(
                    (data["cW"] or 0.0)
                    + (data["bcW"] or 0.0)
                    - (data["pW"] or 0.0)
                    - (data["bdW"] or 0.0),
                    1,
                )
                data["gridW"] = grid
                data["iW"] = round(max(0.0, grid), 1)
                data["eW"] = round(max(0.0, -grid), 1)
            else:
                data["gridW"] = None

            # Meta nur nach Ablauf des TTL auffrischen (schont das API-Limit)
            if time.time() - self._meta_last > META_TTL:
                await self._load_device_meta()

            today = dt_util.now().strftime("%Y-%m-%d")

            # Geräte-Tageszähler aus den kumulativen Zählern ableiten
            self._apply_device_daily(data["devices"], today, time.time())

            # Tages-Statistiken: Cloud via API, Lokal via Integration
            if not self.is_local:
                # Tages-Netzenergie: iW/eW über die Zeit integrieren → Wh-Tageszähler
                # (#25). Muss vor dem await _load_gateway_stats() unten laufen,
                # sonst fließt dessen Netzwerk-Latenz ins Zeitintervall der
                # Integration ein.
                now_t = time.time()
                interval_s = (
                    self.update_interval.total_seconds()
                    if self.update_interval
                    else DEFAULT_SCAN
                )
                max_gap_s = max(3 * interval_s, 30.0)
                if today != self._cloud_grid_day:
                    self._cloud_grid_import_wh = 0.0
                    self._cloud_grid_export_wh = 0.0
                    self._cloud_grid_day = today
                elif self._cloud_grid_t > 0:
                    dt_s = now_t - self._cloud_grid_t
                    if 0 < dt_s <= max_gap_s:
                        self._cloud_grid_import_wh += (data.get("iW") or 0.0) * dt_s / 3600
                        self._cloud_grid_export_wh += (data.get("eW") or 0.0) * dt_s / 3600
                    else:
                        _LOGGER.debug(
                            "Skipping cloud grid energy integration over %.0f s gap", dt_s
                        )
                self._cloud_grid_t = now_t

                if self._stats_date != today:
                    # Tageswechsel: Vortageswerte nicht weiterzeigen, bis der
                    # erste Fetch des neuen Tages gelungen ist
                    self._stats_data = {}
                    self._stats_date = today
                    self._stats_last = 0.0
                if time.time() - self._stats_last > STATS_TTL:
                    await self._load_gateway_stats()
                data["stat_production"] = self._stats_data.get("production")
                data["stat_consumption"] = self._stats_data.get("consumption")
                data["stat_self_consumption"] = self._stats_data.get("selfConsumption")
                _consumption = self._stats_data.get("consumption") or 0
                if _consumption < 10:  # Tagesübergang: Prozentwerte noch nicht aussagekräftig
                    data["stat_self_consumption_rate"] = None
                    data["stat_autarchy_degree"] = None
                else:
                    data["stat_self_consumption_rate"] = self._stats_data.get("selfConsumptionRate")
                    data["stat_autarchy_degree"] = self._stats_data.get("autarchyDegree")
                data["stat_grid_import"] = self._cloud_grid_import_wh
                data["stat_grid_export"] = self._cloud_grid_export_wh

            else:
                # Lokal: pW/cW/iW/eW (W) über die Zeit integrieren → Wh-Tageszähler
                now_t = time.time()
                interval_s = (
                    self.update_interval.total_seconds()
                    if self.update_interval
                    else DEFAULT_SCAN
                )
                # Nach Ausfall/Suspend keine riesige Lücke mit dem aktuellen
                # Leistungswert integrieren (würde einen Energie-Spike erzeugen)
                max_gap_s = max(3 * interval_s, 30.0)
                if today != self._local_day:
                    self._local_production_wh = 0.0
                    self._local_consumption_wh = 0.0
                    self._local_grid_import_wh = 0.0
                    self._local_grid_export_wh = 0.0
                    self._local_day = today
                elif self._local_t > 0:
                    dt_s = now_t - self._local_t
                    if 0 < dt_s <= max_gap_s:
                        self._local_production_wh += (data.get("pW") or 0.0) * dt_s / 3600
                        self._local_consumption_wh += (data.get("cW") or 0.0) * dt_s / 3600
                        self._local_grid_import_wh += (data.get("iW") or 0.0) * dt_s / 3600
                        self._local_grid_export_wh += (data.get("eW") or 0.0) * dt_s / 3600
                    else:
                        _LOGGER.debug(
                            "Skipping local energy integration over %.0f s gap", dt_s
                        )
                self._local_t = now_t
                data["stat_production"] = self._local_production_wh
                data["stat_consumption"] = self._local_consumption_wh
                _self_consumption = max(0.0, self._local_production_wh - self._local_grid_export_wh)
                data["stat_self_consumption"] = _self_consumption
                data["stat_grid_import"] = self._local_grid_import_wh
                data["stat_grid_export"] = self._local_grid_export_wh
                if self._local_consumption_wh < 10:  # Tagesübergang: Prozentwerte noch nicht aussagekräftig
                    data["stat_self_consumption_rate"] = None
                    data["stat_autarchy_degree"] = None
                else:
                    data["stat_self_consumption_rate"] = (
                        min(100.0, 100.0 * _self_consumption / self._local_production_wh)
                        if self._local_production_wh > 0
                        else 0.0
                    )
                    data["stat_autarchy_degree"] = min(
                        100.0, 100.0 * _self_consumption / self._local_consumption_wh
                    )

            # Reine Cloud-Daten (Cloud-Modus oder lokal mit Cloud-Ergänzung).
            # Die Messung je Viertelstunde nutzt das vor den awaits erfasste
            # now_t, damit Netzwerk-Latenz nicht ins Zeitintervall einfließt.
            if self.cloud is not None:
                self._apply_correction_slots(data.get("pW"), today, now_t, max_gap_s)
                if time.time() - self._forecast_last > FORECAST_TTL:
                    await self._load_forecast()
                if time.time() - self._gateway_last > GATEWAY_INFO_TTL:
                    await self._load_gateway_info()

            # Tages-Batterieenergie (beide Modi): bcWh/bdWh-Intervalle aufsummieren.
            # Nur neue Stream-Punkte zählen — bei unverändertem Timestamp t würde
            # dasselbe Intervall sonst mehrfach summiert (Poll < Stream-Intervall).
            # Punkte ohne Timestamp werden übersprungen: ohne t ist kein Dedup
            # möglich und jeder Poll würde dasselbe Intervall erneut summieren.
            if today != self._bat_day:
                self._bat_charge_wh = 0.0
                self._bat_discharge_wh = 0.0
                self._bat_day = today
                self._bat_last_t = None
            point_t = data.get("t")
            if point_t is not None and point_t != self._bat_last_t:
                self._bat_charge_wh += (data.get("bcWh") or 0.0)
                self._bat_discharge_wh += (data.get("bdWh") or 0.0)
                self._bat_last_t = point_t
            data["stat_bat_charge"] = self._bat_charge_wh
            data["stat_bat_discharge"] = self._bat_discharge_wh

            # Tageszähler verzögert persistieren (überleben Neustart/Reload)
            self._schedule_save()

            return data

        except (SolarmanagerAuthError, SolarmanagerRateLimit, SolarmanagerApiError) as err:
            self._raise_mapped_client_error(err)
        except HomeAssistantError:
            raise
        except Exception as err:
            if self.last_update_success:
                _LOGGER.warning("Unexpected error updating Solarmanager: %s", err)
            _LOGGER.debug("Traceback:", exc_info=True)
            raise UpdateFailed(f"Unexpected: {err}") from err
