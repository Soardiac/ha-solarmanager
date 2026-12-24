"""Tests für den Config Flow (Bronze-Anforderung: Setup + Re-Auth)."""
from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.solarmanager.api_client import (
    SolarmanagerApiError,
    SolarmanagerAuthError,
)
from custom_components.solarmanager.const import (
    CONF_API_KEY,
    CONF_CLOUD_API_KEY,
    CONF_CLOUD_EXTENSION,
    CONF_EMAIL,
    CONF_HOST,
    CONF_LOCAL_API_KEY,
    CONF_MERGE_TAGGED,
    CONF_MODE,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_SCHEME,
    CONF_SM_ID,
    DOMAIN,
    MODE_CLOUD,
    MODE_LOCAL,
)

_PATCH_CLOUD = "custom_components.solarmanager.config_flow.SolarmanagerCloud"
_PATCH_LOCAL = "custom_components.solarmanager.config_flow.SolarmanagerLocal"

_CLOUD_INPUT = {
    CONF_EMAIL: "test@example.com",
    CONF_PASSWORD: "secret",
    CONF_SM_ID: "SM-0001",
    CONF_API_KEY: "",
}

_LOCAL_INPUT = {
    CONF_HOST: "192.168.1.100",
    CONF_SCHEME: "http",
    CONF_API_KEY: "",
}


async def _start_user_flow(hass):
    """Flow starten und zurückgeben — bleibt beim Modus-Selector."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "user"
    return result["flow_id"]


# ---------------------------------------------------------------------------
# Modus-Selector
# ---------------------------------------------------------------------------

async def test_user_flow_mode_selector(hass):
    """Erster Schritt zeigt Modus-Auswahl."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "user"
    assert CONF_MODE in result["data_schema"].schema


# ---------------------------------------------------------------------------
# Cloud-Flow
# ---------------------------------------------------------------------------

async def test_cloud_flow_success(hass):
    """Cloud Happy-Path: Modus → Zugangsdaten → Entry angelegt."""
    flow_id = await _start_user_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_MODE: MODE_CLOUD}
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "cloud"

    with patch(_PATCH_CLOUD) as mock_cls:
        mock_cls.return_value.login = AsyncMock()
        mock_cls.return_value.stream_user_v3 = AsyncMock(return_value={})

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], _CLOUD_INPUT
        )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "Solar Manager"
    assert result["data"][CONF_EMAIL] == "test@example.com"
    assert result["data"][CONF_SM_ID] == "SM-0001"
    assert result["data"][CONF_MODE] == MODE_CLOUD


async def test_cloud_flow_auth_error(hass):
    """Falsches Passwort → Formular bleibt mit Fehler 'auth'."""
    flow_id = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_MODE: MODE_CLOUD}
    )

    with patch(_PATCH_CLOUD) as mock_cls:
        mock_cls.return_value.login = AsyncMock(side_effect=SolarmanagerAuthError)

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], _CLOUD_INPUT
        )

    assert result["type"] == FlowResultType.FORM
    assert result["errors"]["base"] == "auth"


async def test_cloud_flow_cannot_connect(hass):
    """API nicht erreichbar → Fehler 'cannot_connect'."""
    flow_id = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_MODE: MODE_CLOUD}
    )

    with patch(_PATCH_CLOUD) as mock_cls:
        mock_cls.return_value.login = AsyncMock(side_effect=SolarmanagerApiError)

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], _CLOUD_INPUT
        )

    assert result["type"] == FlowResultType.FORM
    assert result["errors"]["base"] == "cannot_connect"


async def test_cloud_flow_api_key_only(hass):
    """Nur API Key, keine Zugangsdaten → Entry wird angelegt."""
    flow_id = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_MODE: MODE_CLOUD}
    )

    with patch(_PATCH_CLOUD) as mock_cls:
        mock_cls.return_value.login = AsyncMock()
        mock_cls.return_value.stream_user_v3 = AsyncMock(return_value={})

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_SM_ID: "SM-0001", CONF_API_KEY: "key-123"},
        )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_API_KEY] == "key-123"
    assert result["data"][CONF_EMAIL] == ""
    assert result["data"][CONF_PASSWORD] == ""


async def test_cloud_flow_without_any_auth(hass):
    """Weder Key noch Zugangsdaten → Fehler, ohne die API zu kontaktieren."""
    flow_id = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_MODE: MODE_CLOUD}
    )

    with patch(_PATCH_CLOUD) as mock_cls:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_SM_ID: "SM-0001", CONF_API_KEY: "", CONF_EMAIL: "", CONF_PASSWORD: ""},
        )

    assert result["type"] == FlowResultType.FORM
    assert result["errors"]["base"] == "auth_method_required"
    mock_cls.assert_not_called()


async def test_cloud_flow_password_without_email(hass):
    """Halbe Zugangsdaten zählen nicht als Auth-Weg."""
    flow_id = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_MODE: MODE_CLOUD}
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_SM_ID: "SM-0001", CONF_API_KEY: "", CONF_EMAIL: "", CONF_PASSWORD: "secret"},
    )

    assert result["type"] == FlowResultType.FORM
    assert result["errors"]["base"] == "auth_method_required"


async def test_cloud_flow_empty_api_key_stored_as_none(hass):
    """Leeres Key-Feld landet als None in den Entry-Daten, nicht als Leerstring."""
    flow_id = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_MODE: MODE_CLOUD}
    )

    with patch(_PATCH_CLOUD) as mock_cls:
        mock_cls.return_value.login = AsyncMock()
        mock_cls.return_value.stream_user_v3 = AsyncMock(return_value={})

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], _CLOUD_INPUT
        )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_API_KEY] is None


# ---------------------------------------------------------------------------
# Lokaler Flow
# ---------------------------------------------------------------------------

async def test_local_flow_success(hass):
    """Lokaler Happy-Path: IP + http → Entry angelegt."""
    flow_id = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_MODE: MODE_LOCAL}
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "local"

    with patch(_PATCH_LOCAL) as mock_cls:
        mock_cls.return_value.get_point = AsyncMock(return_value={})

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], _LOCAL_INPUT
        )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "Solar Manager"
    assert result["data"][CONF_MODE] == MODE_LOCAL
    assert result["data"][CONF_HOST] == "192.168.1.100"
    assert result["data"][CONF_SCHEME] == "http"
    assert result["data"][CONF_API_KEY] is None


async def test_local_flow_https(hass):
    """HTTPS-Modus: Scheme separat gespeichert, Host bleibt IP-only."""
    flow_id = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_MODE: MODE_LOCAL}
    )

    with patch(_PATCH_LOCAL) as mock_cls:
        mock_cls.return_value.get_point = AsyncMock(return_value={})

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.100", CONF_SCHEME: "https", CONF_API_KEY: ""},
        )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_HOST] == "192.168.1.100"
    assert result["data"][CONF_SCHEME] == "https"


async def test_local_flow_with_api_key(hass):
    """Lokaler Flow mit API Key → wird gespeichert."""
    flow_id = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_MODE: MODE_LOCAL}
    )

    with patch(_PATCH_LOCAL) as mock_cls:
        mock_cls.return_value.get_point = AsyncMock(return_value={})

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.100", CONF_SCHEME: "http", CONF_API_KEY: "secret123"},
        )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_API_KEY] == "secret123"


async def test_local_flow_duplicate(hass):
    """Gleiches Gateway bereits konfiguriert → already_configured."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_MODE: MODE_LOCAL, CONF_HOST: "192.168.1.100", CONF_SCHEME: "http"},
        unique_id="local_192.168.1.100",
    )
    entry.add_to_hass(hass)

    flow_id = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_MODE: MODE_LOCAL}
    )

    with patch(_PATCH_LOCAL) as mock_cls:
        mock_cls.return_value.get_point = AsyncMock(return_value={})

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.100", CONF_SCHEME: "https", CONF_API_KEY: ""},
        )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_local_flow_cannot_connect(hass):
    """Gateway nicht erreichbar → Fehler 'cannot_connect'."""
    flow_id = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_MODE: MODE_LOCAL}
    )

    with patch(_PATCH_LOCAL) as mock_cls:
        mock_cls.return_value.get_point = AsyncMock(side_effect=SolarmanagerApiError)

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], _LOCAL_INPUT
        )

    assert result["type"] == FlowResultType.FORM
    assert result["errors"]["base"] == "cannot_connect"


# ---------------------------------------------------------------------------
# Reauth
# ---------------------------------------------------------------------------

async def test_reauth_flow_success(hass):
    """Re-Auth (Cloud): neue Zugangsdaten werden gespeichert."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_EMAIL: "old@example.com",
            CONF_PASSWORD: "oldpass",
            CONF_SM_ID: "SM-0001",
            CONF_API_KEY: None,
        },
        unique_id=f"{DOMAIN}_SM-0001",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"

    with patch(_PATCH_CLOUD) as mock_cls, patch.object(
        hass.config_entries, "async_schedule_reload"
    ):
        mock_cls.return_value.login = AsyncMock()

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_EMAIL: "new@example.com", CONF_PASSWORD: "newpass", CONF_API_KEY: ""},
        )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_EMAIL] == "new@example.com"
    assert entry.data[CONF_PASSWORD] == "newpass"


async def test_reauth_flow_auth_error(hass):
    """Re-Auth mit falschem Passwort → Formular bleibt mit Fehler 'auth'."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_EMAIL: "test@example.com",
            CONF_PASSWORD: "oldpass",
            CONF_SM_ID: "SM-0001",
            CONF_API_KEY: None,
        },
        unique_id=f"{DOMAIN}_SM-0001",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )

    with patch(_PATCH_CLOUD) as mock_cls:
        mock_cls.return_value.login = AsyncMock(side_effect=SolarmanagerAuthError)

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_EMAIL: "test@example.com", CONF_PASSWORD: "wrong", CONF_API_KEY: ""},
        )

    assert result["type"] == FlowResultType.FORM
    assert result["errors"]["base"] == "auth"


async def test_reauth_api_key_only_keeps_credentials(hass):
    """Re-Auth nur mit API Key → gespeicherte E-Mail/Passwort bleiben erhalten."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_EMAIL: "old@example.com",
            CONF_PASSWORD: "oldpass",
            CONF_SM_ID: "SM-0001",
            CONF_API_KEY: None,
        },
        unique_id=f"{DOMAIN}_SM-0001",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )

    with patch(_PATCH_CLOUD) as mock_cls, patch.object(
        hass.config_entries, "async_schedule_reload"
    ):
        mock_cls.return_value.login = AsyncMock()

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_EMAIL: "", CONF_PASSWORD: "", CONF_API_KEY: "new-api-key"},
        )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_EMAIL] == "old@example.com"
    assert entry.data[CONF_PASSWORD] == "oldpass"
    assert entry.data[CONF_API_KEY] == "new-api-key"


async def test_reauth_local_updates_api_key(hass):
    """Re-Auth (Lokal): neuer API Key wird validiert und gespeichert."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_MODE: MODE_LOCAL,
            CONF_HOST: "192.168.1.100",
            CONF_SCHEME: "http",
            CONF_API_KEY: "old-key",
        },
        unique_id="local_192.168.1.100",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "reauth_local"

    with patch(_PATCH_LOCAL) as mock_cls, patch.object(
        hass.config_entries, "async_schedule_reload"
    ):
        mock_cls.return_value.get_point = AsyncMock(return_value={})

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_API_KEY: "new-key"}
        )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_API_KEY] == "new-key"
    # Host/Scheme bleiben unangetastet
    assert entry.data[CONF_HOST] == "192.168.1.100"
    assert entry.data[CONF_SCHEME] == "http"


async def test_reauth_local_auth_error_keeps_form(hass):
    """Re-Auth (Lokal) mit falschem Key → Formular bleibt mit Fehler 'auth'."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_MODE: MODE_LOCAL, CONF_HOST: "192.168.1.100", CONF_SCHEME: "http"},
        unique_id="local_192.168.1.100",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )

    with patch(_PATCH_LOCAL) as mock_cls:
        mock_cls.return_value.get_point = AsyncMock(side_effect=SolarmanagerAuthError)

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_API_KEY: "wrong-key"}
        )

    assert result["type"] == FlowResultType.FORM
    assert result["errors"]["base"] == "auth"


# ---------------------------------------------------------------------------
# Reconfigure
# ---------------------------------------------------------------------------

async def test_reconfigure_cloud_success(hass):
    """Reconfigure (Cloud): sm_id wird geaendert, unique_id/title folgen."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_MODE: MODE_CLOUD,
            CONF_EMAIL: "test@example.com",
            CONF_PASSWORD: "secret",
            CONF_SM_ID: "SM-0001",
            CONF_API_KEY: None,
        },
        unique_id=f"{DOMAIN}_SM-0001",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
        data=entry.data,
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "reconfigure_cloud"

    with patch(_PATCH_CLOUD) as mock_cls, patch.object(
        hass.config_entries, "async_schedule_reload"
    ):
        mock_cls.return_value.login = AsyncMock()
        mock_cls.return_value.stream_user_v3 = AsyncMock(return_value={})

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_EMAIL: "", CONF_PASSWORD: "", CONF_SM_ID: "SM-0002", CONF_API_KEY: ""},
        )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_SM_ID] == "SM-0002"
    assert entry.data[CONF_EMAIL] == "test@example.com"  # leer -> behalten
    assert entry.unique_id == f"{DOMAIN}_SM-0002"


async def test_reconfigure_cloud_duplicate_sm_id_aborts(hass):
    """Reconfigure auf eine sm_id, die ein anderer Eintrag nutzt -> Abbruch."""
    other = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_MODE: MODE_CLOUD, CONF_SM_ID: "SM-0002"},
        unique_id=f"{DOMAIN}_SM-0002",
    )
    other.add_to_hass(hass)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_MODE: MODE_CLOUD,
            CONF_EMAIL: "test@example.com",
            CONF_PASSWORD: "secret",
            CONF_SM_ID: "SM-0001",
        },
        unique_id=f"{DOMAIN}_SM-0001",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
        data=entry.data,
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_EMAIL: "", CONF_PASSWORD: "", CONF_SM_ID: "SM-0002", CONF_API_KEY: ""},
    )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reconfigure_local_success(hass):
    """Reconfigure (Lokal): Host-Wechsel aktualisiert Daten und unique_id."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_MODE: MODE_LOCAL, CONF_HOST: "192.168.1.100", CONF_SCHEME: "http"},
        unique_id="local_192.168.1.100",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
        data=entry.data,
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "reconfigure_local"

    with patch(_PATCH_LOCAL) as mock_cls, patch.object(
        hass.config_entries, "async_schedule_reload"
    ):
        mock_cls.return_value.get_point = AsyncMock(return_value={})

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_SCHEME: "https", CONF_API_KEY: ""},
        )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_HOST] == "192.168.1.50"
    assert entry.data[CONF_SCHEME] == "https"
    assert entry.unique_id == "local_192.168.1.50"


# ---------------------------------------------------------------------------
# Reconfigure: Modus-Selector / Moduswechsel
# ---------------------------------------------------------------------------

async def _start_reconfigure_flow(hass, entry):
    """Reconfigure-Flow starten wie die echte UI: nur Context, kein data=.

    (Der echte Frontend-POST ruft async_init nur mit `context` auf --
    `data=entry.data` wie in den älteren Reconfigure-Tests dient dort nur der
    Kompatibilität, würde hier aber den neuen Modus-Selector überspringen.)
    """
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    return result["flow_id"]


async def test_reconfigure_shows_mode_selector(hass):
    """Reconfigure zeigt zuerst den Modus-Selector, vorbelegt mit dem aktuellen Modus."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_MODE: MODE_LOCAL, CONF_HOST: "192.168.1.100", CONF_SCHEME: "http"},
        unique_id="local_192.168.1.100",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    mode_key = next(k for k in result["data_schema"].schema if k == CONF_MODE)
    assert mode_key.default() == MODE_LOCAL


async def test_reconfigure_same_mode_routes_to_existing_step(hass):
    """Gleicher Modus im Selector -> bestehender In-Place-Reconfigure-Schritt."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_MODE: MODE_CLOUD,
            CONF_EMAIL: "test@example.com",
            CONF_PASSWORD: "secret",
            CONF_SM_ID: "SM-0001",
            CONF_API_KEY: None,
        },
        unique_id=f"{DOMAIN}_SM-0001",
    )
    entry.add_to_hass(hass)

    flow_id = await _start_reconfigure_flow(hass, entry)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_MODE: MODE_CLOUD}
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "reconfigure_cloud"


async def test_switch_cloud_to_local_success(hass):
    """Moduswechsel Cloud -> Lokal ohne Cloud-Ergänzung: unique_id folgt, der
    (vom Nutzer vergebene) Titel bleibt, Cloud-Zugangsdaten bleiben gemerkt."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_MODE: MODE_CLOUD,
            CONF_EMAIL: "test@example.com",
            CONF_PASSWORD: "secret",
            CONF_SM_ID: "SM-0001",
            CONF_API_KEY: None,
        },
        unique_id=f"{DOMAIN}_SM-0001",
        title="Mein PV",
    )
    entry.add_to_hass(hass)

    flow_id = await _start_reconfigure_flow(hass, entry)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_MODE: MODE_LOCAL}
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "switch_to_local"

    with patch(_PATCH_LOCAL) as mock_cls, patch.object(
        hass.config_entries, "async_schedule_reload"
    ):
        mock_cls.return_value.get_point = AsyncMock(return_value={})

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {**_LOCAL_INPUT, CONF_CLOUD_EXTENSION: False}
        )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_MODE] == MODE_LOCAL
    assert entry.data[CONF_HOST] == "192.168.1.100"
    assert entry.data[CONF_EMAIL] == "test@example.com"  # gemerkt für den Rückwechsel
    assert CONF_CLOUD_EXTENSION not in entry.options
    assert entry.unique_id == "local_192.168.1.100"
    assert entry.title == "Mein PV"


async def test_switch_local_to_cloud_success(hass):
    """Moduswechsel Lokal -> Cloud: unique_id folgt, der (vom Nutzer vergebene)
    Titel bleibt, die lokalen Verbindungsdaten bleiben gemerkt."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_MODE: MODE_LOCAL, CONF_HOST: "192.168.1.100", CONF_SCHEME: "http"},
        unique_id="local_192.168.1.100",
        title="Mein PV",
    )
    entry.add_to_hass(hass)

    flow_id = await _start_reconfigure_flow(hass, entry)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_MODE: MODE_CLOUD}
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "switch_to_cloud"

    with patch(_PATCH_CLOUD) as mock_cls, patch.object(
        hass.config_entries, "async_schedule_reload"
    ):
        mock_cls.return_value.login = AsyncMock()
        mock_cls.return_value.stream_user_v3 = AsyncMock(return_value={})

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], _CLOUD_INPUT
        )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_MODE] == MODE_CLOUD
    assert entry.data[CONF_SM_ID] == "SM-0001"
    assert entry.data[CONF_HOST] == "192.168.1.100"  # gemerkt für den Rückwechsel
    assert entry.unique_id == f"{DOMAIN}_SM-0001"
    assert entry.title == "Mein PV"


async def test_switch_duplicate_unique_id_aborts(hass):
    """Moduswechsel auf eine unique_id, die ein anderer Eintrag nutzt -> Abbruch."""
    other = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_MODE: MODE_LOCAL, CONF_HOST: "192.168.1.100", CONF_SCHEME: "http"},
        unique_id="local_192.168.1.100",
    )
    other.add_to_hass(hass)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_MODE: MODE_CLOUD,
            CONF_EMAIL: "test@example.com",
            CONF_PASSWORD: "secret",
            CONF_SM_ID: "SM-0001",
            CONF_API_KEY: None,
        },
        unique_id=f"{DOMAIN}_SM-0001",
    )
    entry.add_to_hass(hass)

    flow_id = await _start_reconfigure_flow(hass, entry)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_MODE: MODE_LOCAL}
    )
    assert result["step_id"] == "switch_to_local"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], _LOCAL_INPUT
    )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "already_configured"


# ---------------------------------------------------------------------------
# Options-Flow
# ---------------------------------------------------------------------------

def _options_entry(hass) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_MODE: MODE_CLOUD,
            CONF_EMAIL: "test@example.com",
            CONF_PASSWORD: "secret",
            CONF_SM_ID: "SM-0001",
            CONF_API_KEY: None,
        },
        options={CONF_SCAN_INTERVAL: 10},
        unique_id=f"{DOMAIN}_SM-0001",
    )
    entry.add_to_hass(hass)
    return entry


async def test_options_flow_api_key_and_interval_single_reload(hass):
    """API Key + Intervall geändert → Data und Options gesetzt, genau EIN Reload.

    Den Reload plant OptionsFlowWithReload nach Flow-Abschluss (Options
    geändert); der Data-Update darf keinen zusätzlichen auslösen.
    """
    entry = _options_entry(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == FlowResultType.FORM

    with patch(_PATCH_CLOUD) as mock_cls, patch.object(
        hass.config_entries, "async_schedule_reload"
    ) as mock_reload:
        mock_cls.return_value.login = AsyncMock()

        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {CONF_API_KEY: "new-key", CONF_SCAN_INTERVAL: 30},
        )
        await hass.async_block_till_done()

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.data[CONF_API_KEY] == "new-key"
    assert entry.options[CONF_SCAN_INTERVAL] == 30
    assert mock_reload.call_count == 1


async def test_options_flow_api_key_only_still_reloads(hass):
    """Nur API Key geändert (Options unverändert) → trotzdem genau EIN Reload.

    OptionsFlowWithReload lädt nur bei geänderten Options neu; für den
    Data-only-Fall plant der Flow den Reload selbst.
    """
    entry = _options_entry(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == FlowResultType.FORM

    with patch(_PATCH_CLOUD) as mock_cls, patch.object(
        hass.config_entries, "async_schedule_reload"
    ) as mock_reload:
        mock_cls.return_value.login = AsyncMock()

        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {CONF_API_KEY: "new-key", CONF_SCAN_INTERVAL: 10},
        )
        await hass.async_block_till_done()

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.data[CONF_API_KEY] == "new-key"
    assert entry.options[CONF_SCAN_INTERVAL] == 10
    assert mock_reload.call_count == 1


async def test_options_flow_stores_and_clears_generator_kwp(hass):
    """Generatorleistung: Wert speichern, leeres Feld entfernt den Schlüssel wieder."""
    from custom_components.solarmanager.const import CONF_GENERATOR_KWP

    entry = _options_entry(hass)

    with patch.object(hass.config_entries, "async_schedule_reload"):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        assert result["description_placeholders"]["api_kwp"] == "nicht verfügbar"
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_SCAN_INTERVAL: 10, CONF_GENERATOR_KWP: 11.2}
        )
        await hass.async_block_till_done()
        assert result["type"] == FlowResultType.CREATE_ENTRY
        assert entry.options[CONF_GENERATOR_KWP] == 11.2

        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_SCAN_INTERVAL: 10}
        )
        await hass.async_block_till_done()
    assert CONF_GENERATOR_KWP not in entry.options


async def test_options_flow_shows_kwp_from_solar_manager(hass):
    """Der Wert aus Solar Manager erscheint als Orientierung in der Beschreibung."""
    from types import SimpleNamespace

    entry = _options_entry(hass)
    entry.runtime_data = SimpleNamespace(api_kwp=10.0)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["description_placeholders"]["api_kwp"] == "10 kWp"


# -------------------- Lokal mit Cloud-Ergänzung --------------------


async def _local_with_extension(hass) -> dict:
    flow_id = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, {CONF_MODE: MODE_LOCAL})
    with patch(_PATCH_LOCAL) as mock_cls:
        mock_cls.return_value.get_point = AsyncMock(return_value={})
        return await hass.config_entries.flow.async_configure(
            result["flow_id"], {**_LOCAL_INPUT, CONF_CLOUD_EXTENSION: True}
        )


async def test_local_flow_with_cloud_extension_creates_entry(hass):
    result = await _local_with_extension(hass)
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "local_cloud"

    with patch(_PATCH_CLOUD) as mock_cls:
        mock_cls.return_value.login = AsyncMock()
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_SM_ID: "SM-0001", CONF_CLOUD_API_KEY: "cloud-key"}
        )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_MODE] == MODE_LOCAL
    assert result["data"][CONF_SM_ID] == "SM-0001"
    assert result["data"][CONF_CLOUD_API_KEY] == "cloud-key"
    assert result["options"] == {CONF_MERGE_TAGGED: True, CONF_CLOUD_EXTENSION: True}
    # Angemeldet wird ausschliesslich mit dem API-Key, nie mit E-Mail/Passwort
    assert mock_cls.call_args.kwargs["api_key"] == "cloud-key"
    assert mock_cls.call_args.kwargs["email"] == ""


async def test_local_flow_cloud_extension_requires_valid_key(hass):
    result = await _local_with_extension(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_SM_ID: "SM-0001", CONF_CLOUD_API_KEY: ""}
    )
    assert result["errors"] == {"base": "cloud_api_key_required"}

    with patch(_PATCH_CLOUD) as mock_cls:
        mock_cls.return_value.login = AsyncMock(side_effect=SolarmanagerAuthError("401"))
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_SM_ID: "SM-0001", CONF_CLOUD_API_KEY: "wrong"}
        )
    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {"base": "auth"}


def _local_options_entry(hass, *, extension: bool = False) -> MockConfigEntry:
    data = {CONF_MODE: MODE_LOCAL, CONF_HOST: "192.168.1.100", CONF_SCHEME: "http", CONF_API_KEY: None}
    options = {CONF_SCAN_INTERVAL: 10}
    if extension:
        data |= {CONF_SM_ID: "SM-0001", CONF_CLOUD_API_KEY: "cloud-key"}
        options[CONF_CLOUD_EXTENSION] = True
    entry = MockConfigEntry(domain=DOMAIN, data=data, options=options, unique_id="local_192.168.1.100")
    entry.add_to_hass(hass)
    return entry


async def test_options_enable_cloud_extension(hass):
    entry = _local_options_entry(hass)

    with patch.object(hass.config_entries, "async_schedule_reload"):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_SCAN_INTERVAL: 10, CONF_CLOUD_EXTENSION: True}
        )
        assert result["step_id"] == "cloud"

        with patch(_PATCH_CLOUD) as mock_cls:
            mock_cls.return_value.login = AsyncMock()
            result = await hass.config_entries.options.async_configure(
                result["flow_id"], {CONF_SM_ID: "SM-0001", CONF_CLOUD_API_KEY: "cloud-key"}
            )
        await hass.async_block_till_done()

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_CLOUD_EXTENSION] is True
    assert entry.data[CONF_SM_ID] == "SM-0001"
    assert entry.data[CONF_CLOUD_API_KEY] == "cloud-key"


async def test_options_confirm_without_changes_keeps_key_without_cloud_call(hass):
    entry = _local_options_entry(hass, extension=True)

    with patch.object(hass.config_entries, "async_schedule_reload"):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_SCAN_INTERVAL: 30, CONF_CLOUD_EXTENSION: True}
        )
        with patch(_PATCH_CLOUD) as mock_cls:
            result = await hass.config_entries.options.async_configure(
                result["flow_id"], {CONF_SM_ID: "SM-0001", CONF_CLOUD_API_KEY: ""}
            )
        await hass.async_block_till_done()

    mock_cls.assert_not_called()
    assert entry.options[CONF_SCAN_INTERVAL] == 30
    assert entry.data[CONF_CLOUD_API_KEY] == "cloud-key"


async def test_options_disable_cloud_extension_keeps_credentials(hass):
    entry = _local_options_entry(hass, extension=True)

    with patch.object(hass.config_entries, "async_schedule_reload"):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_SCAN_INTERVAL: 10, CONF_CLOUD_EXTENSION: False}
        )
        await hass.async_block_till_done()

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert CONF_CLOUD_EXTENSION not in entry.options
    # Gemerkt fürs Wiedereinschalten; ohne Schalter werden sie nie benutzt
    assert entry.data[CONF_CLOUD_API_KEY] == "cloud-key"


async def test_reconfigure_local_keeps_cloud_extension(hass):
    """Host-Wechsel lokal: Cloud-Ergänzung (Schalter und Zugangsdaten) bleibt erhalten."""
    entry = _local_options_entry(hass, extension=True)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
        data=entry.data,
    )
    with patch(_PATCH_LOCAL) as mock_cls, patch.object(hass.config_entries, "async_schedule_reload"):
        mock_cls.return_value.get_point = AsyncMock(return_value={})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.1.50", CONF_SCHEME: "http", CONF_API_KEY: ""},
        )

    assert result["type"] == FlowResultType.ABORT
    assert entry.data[CONF_HOST] == "192.168.1.50"
    assert entry.data[CONF_SM_ID] == "SM-0001"
    assert entry.data[CONF_CLOUD_API_KEY] == "cloud-key"
    assert entry.options[CONF_CLOUD_EXTENSION] is True


# -------------------- Moduswechsel mit gemerkten Daten --------------------

def _cloud_api_key_entry(hass, **extra) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_MODE: MODE_CLOUD,
            CONF_SM_ID: "SM-0001",
            CONF_EMAIL: "",
            CONF_PASSWORD: "",
            CONF_API_KEY: "cloud-key",
            **extra,
        },
        unique_id=f"{DOMAIN}_SM-0001",
    )
    entry.add_to_hass(hass)
    return entry


async def test_switch_cloud_to_local_with_extension_in_one_step(hass):
    """Cloud mit API-Key -> Lokal + Cloud-Ergänzung: ein einziger Schritt."""
    entry = _cloud_api_key_entry(hass)

    flow_id = await _start_reconfigure_flow(hass, entry)
    result = await hass.config_entries.flow.async_configure(flow_id, {CONF_MODE: MODE_LOCAL})
    with patch(_PATCH_LOCAL) as mock_cls, patch(_PATCH_CLOUD) as mock_cloud, patch.object(
        hass.config_entries, "async_schedule_reload"
    ):
        mock_cls.return_value.get_point = AsyncMock(return_value={})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {**_LOCAL_INPUT, CONF_CLOUD_EXTENSION: True}
        )

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    mock_cloud.assert_not_called()  # Key lief eben noch, keine erneute Prüfung
    assert entry.data[CONF_MODE] == MODE_LOCAL
    assert entry.data[CONF_SM_ID] == "SM-0001"
    assert entry.data[CONF_CLOUD_API_KEY] == "cloud-key"
    assert entry.options[CONF_CLOUD_EXTENSION] is True


async def test_switch_cloud_with_password_to_local_extension_asks_for_key(hass):
    """Cloud mit E-Mail/Passwort -> Lokal + Ergänzung: smId vorbelegt, Key nachfragen."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_MODE: MODE_CLOUD,
            CONF_SM_ID: "SM-0001",
            CONF_EMAIL: "test@example.com",
            CONF_PASSWORD: "secret",
            CONF_API_KEY: None,
        },
        unique_id=f"{DOMAIN}_SM-0001",
    )
    entry.add_to_hass(hass)

    flow_id = await _start_reconfigure_flow(hass, entry)
    result = await hass.config_entries.flow.async_configure(flow_id, {CONF_MODE: MODE_LOCAL})
    with patch(_PATCH_LOCAL) as mock_cls:
        mock_cls.return_value.get_point = AsyncMock(return_value={})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {**_LOCAL_INPUT, CONF_CLOUD_EXTENSION: True}
        )
    assert result["step_id"] == "switch_to_local_cloud"
    sm_key = next(k for k in result["data_schema"].schema if k == CONF_SM_ID)
    assert sm_key.default() == "SM-0001"

    with patch(_PATCH_CLOUD) as mock_cloud, patch.object(
        hass.config_entries, "async_schedule_reload"
    ):
        mock_cloud.return_value.login = AsyncMock()
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_SM_ID: "SM-0001", CONF_CLOUD_API_KEY: "new-key"}
        )

    assert result["type"] == FlowResultType.ABORT
    assert entry.data[CONF_MODE] == MODE_LOCAL
    assert entry.data[CONF_CLOUD_API_KEY] == "new-key"
    assert entry.options[CONF_CLOUD_EXTENSION] is True


async def test_round_trip_prefills_remembered_values(hass):
    """Cloud -> Lokal: Host vorbelegt, leeres Key-Feld übernimmt den gemerkten lokalen Key."""
    entry = _cloud_api_key_entry(
        hass, **{CONF_HOST: "192.168.1.77", CONF_SCHEME: "https", CONF_LOCAL_API_KEY: "local-key"}
    )

    flow_id = await _start_reconfigure_flow(hass, entry)
    result = await hass.config_entries.flow.async_configure(flow_id, {CONF_MODE: MODE_LOCAL})
    host_key = next(k for k in result["data_schema"].schema if k == CONF_HOST)
    assert host_key.default() == "192.168.1.77"

    with patch(_PATCH_LOCAL) as mock_cls, patch.object(hass.config_entries, "async_schedule_reload"):
        mock_cls.return_value.get_point = AsyncMock(return_value={})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: "192.168.1.77",
                CONF_SCHEME: "https",
                CONF_API_KEY: "",
                CONF_CLOUD_EXTENSION: False,
            },
        )

    assert result["type"] == FlowResultType.ABORT
    assert mock_cls.call_args.kwargs["api_key"] == "local-key"
    assert entry.data[CONF_API_KEY] == "local-key"


async def test_switch_local_to_cloud_uses_remembered_cloud_key(hass):
    """Lokal mit Cloud-Ergänzung -> Cloud: smId vorbelegt, leeres Key-Feld übernimmt den Key."""
    entry = _local_options_entry(hass, extension=True)

    flow_id = await _start_reconfigure_flow(hass, entry)
    result = await hass.config_entries.flow.async_configure(flow_id, {CONF_MODE: MODE_CLOUD})
    sm_key = next(k for k in result["data_schema"].schema if k == CONF_SM_ID)
    assert sm_key.default() == "SM-0001"

    with patch(_PATCH_CLOUD) as mock_cls, patch.object(hass.config_entries, "async_schedule_reload"):
        mock_cls.return_value.login = AsyncMock()
        mock_cls.return_value.stream_user_v3 = AsyncMock(return_value={})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_SM_ID: "SM-0001", CONF_API_KEY: "", CONF_EMAIL: "", CONF_PASSWORD: ""},
        )

    assert result["type"] == FlowResultType.ABORT
    assert entry.data[CONF_MODE] == MODE_CLOUD
    assert entry.data[CONF_API_KEY] == "cloud-key"
    assert entry.data[CONF_HOST] == "192.168.1.100"


async def test_options_flow_merge_tagged_is_off_for_existing_entries(hass):
    """Bestehende Einträge ohne die Option: Standard aus, Einschalten wird gespeichert."""
    entry = _options_entry(hass)
    with patch.object(hass.config_entries, "async_schedule_reload"):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        assert result["data_schema"]({})[CONF_MERGE_TAGGED] is False
        await hass.config_entries.options.async_configure(
            result["flow_id"], user_input={CONF_MERGE_TAGGED: True}
        )

    assert entry.options[CONF_MERGE_TAGGED] is True


async def test_options_merge_tagged_only_offered_with_cloud(hass):
    """Rein lokal wirkt die Option nicht und wird nicht angezeigt; mit
    Cloud-Ergänzung steht sie im Schritt mit den Cloud-Zugangsdaten."""
    entry = _local_options_entry(hass, extension=True)
    with patch.object(hass.config_entries, "async_schedule_reload"):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        assert CONF_MERGE_TAGGED not in result["data_schema"].schema
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], user_input={CONF_CLOUD_EXTENSION: True}
        )
        assert result["step_id"] == "cloud"
        assert CONF_MERGE_TAGGED in result["data_schema"].schema
        await hass.config_entries.options.async_configure(
            result["flow_id"],
            user_input={CONF_SM_ID: entry.data[CONF_SM_ID], CONF_MERGE_TAGGED: True},
        )

    assert entry.options[CONF_MERGE_TAGGED] is True
