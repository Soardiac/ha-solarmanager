# grouping.py — Geräte mit gleichem Solar-Manager-Tag zu einem HA-Gerät zusammenfassen
from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

# Reine Messgeräte: gehen in einem anderen Gerät mit gleichem Tag auf. Sie
# haben keine Steuer-Entitäten, daher entstehen dabei keine doppelten Modi.
METER_TYPES = frozenset({"energymeasurement", "submeter"})
SENSOR_TYPES = METER_TYPES | {"temperature", "inputdevice"}


@dataclass(frozen=True, slots=True)
class MergedDevice:
    """Zuordnung eines Messgeräts zu seinem Hauptgerät."""

    main_id: str
    label: str  # Zusatz im Entitätsnamen, z. B. „Temperatur (Shelly)“


def _type(meta: Mapping[str, Any]) -> str:
    return (meta.get("type") or "").lower()


def _find_main(members: dict[str, Mapping[str, Any]]) -> str | None:
    """Hauptgerät einer Tag-Gruppe; None, wenn es nicht eindeutig ist."""
    mains = [i for i, m in members.items() if _type(m) not in SENSOR_TYPES]
    if not mains:
        # Nur Messgeräte: der Energiezähler steht für das Gerät
        mains = [i for i, m in members.items() if _type(m) in METER_TYPES]
    return mains[0] if len(mains) == 1 else None


def merge_by_tag(device_meta: Mapping[str, Mapping[str, Any]]) -> dict[str, MergedDevice]:
    """Messgeräte je Tag ihrem Hauptgerät zuordnen: {Messgerät-ID: MergedDevice}.

    Zusammengefasst wird nur bei eindeutigem Hauptgerät. Zwei Smart Plugs mit
    dem Tag „Garten“ bleiben also getrennt. Geräte ohne Tag bleiben immer
    eigenständig; die lokale API liefert keine Tags.
    """
    by_tag: dict[str, dict[str, Mapping[str, Any]]] = defaultdict(dict)
    for dev_id, meta in device_meta.items():
        tag = (meta.get("raw") or {}).get("tag")
        if isinstance(tag, str) and tag.strip():
            by_tag[tag.strip()][dev_id] = meta

    merged: dict[str, MergedDevice] = {}
    for members in by_tag.values():
        main_id = _find_main(members)
        if main_id is None:
            continue
        used: set[str] = set()
        # Sortiert, damit die Nummerierung nicht von der API-Reihenfolge abhängt
        for dev_id in sorted(members):
            if dev_id == main_id:
                continue
            meta = members[dev_id]
            base = label = meta["raw"].get("deviceKey") or _type(meta)
            number = 1
            while label in used:
                number += 1
                label = f"{base} {number}"
            used.add(label)
            merged[dev_id] = MergedDevice(main_id, label)
    return merged


def dump_merged(merged: Mapping[str, MergedDevice]) -> dict[str, list[str]]:
    """JSON-Form für den Store."""
    return {dev_id: [m.main_id, m.label] for dev_id, m in merged.items()}


def load_merged(stored: Any) -> dict[str, MergedDevice]:
    """Gegenstück zu dump_merged; unbrauchbare Einträge werden übersprungen."""
    if not isinstance(stored, dict):
        return {}
    return {
        dev_id: MergedDevice(*value)
        for dev_id, value in stored.items()
        if isinstance(value, list) and len(value) == 2 and all(isinstance(v, str) for v in value)
    }
