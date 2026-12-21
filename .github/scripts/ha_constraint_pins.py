"""Gibt die HA-Pins aus package_constraints.txt für alle installierten Pakete aus.

Für den HA-Frühwarnungs-Job (.github/workflows/ha-canary.yml). HA installiert seine
Abhängigkeiten selbst immer mit package_constraints.txt, pip tut das bei
`pip install homeassistant` aber nicht. Ohne die Constraints zieht pip für transitive
Abhängigkeiten ohne Obergrenze die neueste Version, auch wenn HA sie noch nicht
unterstützt. Beispiel Dezember 2026: home-assistant-bluetooth verlangt nur
`habluetooth>=4.0`, HA pinnt 7.2.1, pip holte 10.0.1, und damit fehlte
`habluetooth.util.recover_adapter`, das phccc in einer Fixture patcht.

Aufruf: python ha_constraint_pins.py > pins.txt && pip install -r pins.txt
"""

import importlib.metadata as metadata
import re
from pathlib import Path

import homeassistant


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


installed = {normalize(dist.metadata["Name"]) for dist in metadata.distributions()}
constraints = Path(homeassistant.__file__).parent / "package_constraints.txt"

for line in constraints.read_text(encoding="utf-8").splitlines():
    spec = line.split("#")[0].strip()
    match = re.match(r"([A-Za-z0-9_.\-]+)(\[[^\]]*\])?\s*==", spec)
    if match and normalize(match.group(1)) in installed:
        print(spec)
