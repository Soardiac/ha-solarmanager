"""Kompatibilitäts-Shims für den HA-Frühwarnungs-Job (.github/workflows/ha-canary.yml).

pytest-homeassistant-custom-component (phccc) pinnt eine feste HA-Version und hinkt
neuen HA-Releases oft Wochen hinterher. Der Frühwarnungs-Job installiert die neueste
HA trotzdem darüber; dieses Skript glättet die bekannten Brüche. Jeder Shim greift
nur, wenn er nötig ist — mit einem passenden phccc ist das Skript ein No-op.
"""

import sysconfig
from pathlib import Path

site_packages = Path(sysconfig.get_paths()["purelib"])

# 1) HA >= 2026.11 aliast `httpx` auf `httpx2` in homeassistant/__init__.py. Das muss vor
#    jedem `import httpx` passieren, das pytest-Plugin `respx` lädt httpx aber früher
#    ("httpx was already imported"). Eine .pth-Datei setzt den Alias beim Interpreterstart.
#    alias_httpx() ist idempotent, der spätere Aufruf durch HA ist dann ein No-op.
if (site_packages / "httpx2").is_dir():
    (site_packages / "ha_httpx2_alias.pth").write_text(
        'import sys; exec("try:\\n import httpx2; httpx2.alias_httpx()\\n'
        'except Exception:\\n pass")\n',
        encoding="utf-8",
    )
    print("Shim: httpx2-Alias beim Interpreterstart aktiviert")

# 2) HA >= 2026.11 exportiert _clear_logger_overwrites nicht mehr aus
#    homeassistant.components.logger (liegt in logger.helpers), phccc 0.13.375 importiert
#    es noch von dort.
common = site_packages / "pytest_homeassistant_custom_component" / "common.py"
logger_init = site_packages / "homeassistant" / "components" / "logger" / "__init__.py"
needle = "    _clear_logger_overwrites,\n)"
source = common.read_text(encoding="utf-8")
if needle in source and "_clear_logger_overwrites" not in logger_init.read_text(encoding="utf-8"):
    common.write_text(
        source.replace(
            needle,
            ")\nfrom homeassistant.components.logger.helpers import _clear_logger_overwrites",
            1,
        ),
        encoding="utf-8",
    )
    print("Shim: _clear_logger_overwrites-Import in phccc umgebogen")
