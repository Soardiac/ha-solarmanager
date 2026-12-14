"""Verfolgt die Swagger-Spezifikation der Solar-Manager-Cloud-API (.github/workflows/api-spec.yml).

Lädt die Spec, speichert sie normalisiert (sortierte Schlüssel, eingerückt) unter
.github/solarmanager-api/swagger.json und schreibt eine Markdown-Zusammenfassung der
Änderungen gegenüber der bisher eingecheckten Fassung:

- alte → neue Version (`info.version`)
- hinzugekommene, entfernte und geänderte Endpunkte (Methode + Pfad)
- hinzugekommene, entfernte und geänderte Schemas (`definitions`)

Endpunkte, die die Integration selbst aufruft, werden hervorgehoben. Welche das sind,
liest das Skript aus den Pfadangaben in custom_components/solarmanager/api_client.py.

Aufruf: python swagger_track.py <zusammenfassung.md>
Ausgabe in $GITHUB_OUTPUT: changed=true|false, version=<neue Version>,
contract_changed=true|false (false = nur die Versionsnummer hat sich geändert).
"""

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

SPEC_URL = "https://cloud.solar-manager.ch/solarManager/swagger.json"
ROOT = Path(__file__).resolve().parents[2]
SPEC_FILE = ROOT / ".github" / "solarmanager-api" / "swagger.json"
API_CLIENT = ROOT / "custom_components" / "solarmanager" / "api_client.py"
HTTP_METHODS = {"get", "put", "post", "delete", "patch", "head", "options"}


def fetch_spec() -> dict:
    req = urllib.request.Request(SPEC_URL, headers={"User-Agent": "ha-solarmanager-ci"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        spec = json.load(resp)
    if not isinstance(spec, dict) or "paths" not in spec or "info" not in spec:
        raise SystemExit(f"Unerwartete Antwort von {SPEC_URL}: keine Swagger-Spec")
    return spec


def normalize(spec: dict) -> str:
    return json.dumps(spec, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def operations(spec: dict) -> dict[str, dict]:
    """{"GET /v1/…": operation} für alle Endpunkte."""
    ops = {}
    for path, item in spec.get("paths", {}).items():
        for method, op in item.items():
            if method in HTTP_METHODS:
                ops[f"{method.upper()} {path}"] = op
    return ops


def used_paths() -> set[str]:
    text = API_CLIENT.read_text(encoding="utf-8")
    return set(re.findall(r"/v\d+/[A-Za-z0-9{}/_-]+", text))


def diff_keys(old: dict, new: dict) -> tuple[list[str], list[str], list[str]]:
    added = sorted(new.keys() - old.keys())
    removed = sorted(old.keys() - new.keys())
    changed = sorted(k for k in old.keys() & new.keys() if old[k] != new[k])
    return added, removed, changed


def section(title: str, items: list[str], used: set[str]) -> list[str]:
    if not items:
        return []
    lines = [f"### {title} ({len(items)})", ""]
    for item in items:
        path = item.split(" ", 1)[-1]
        mark = " ⚠️ **von der Integration genutzt**" if path in used else ""
        lines.append(f"- `{item}`{mark}")
    return [*lines, ""]


def summarize(old: dict | None, new: dict) -> tuple[str, bool]:
    new_version = new["info"].get("version", "?")
    if old is None:
        return f"Erste Fassung der Spec eingecheckt: **{new_version}**.\n", True

    old_version = old["info"].get("version", "?")
    used = used_paths()
    ops_added, ops_removed, ops_changed = diff_keys(operations(old), operations(new))
    defs_added, defs_removed, defs_changed = diff_keys(
        old.get("definitions", {}), new.get("definitions", {})
    )

    old_rest = {k: v for k, v in old.items() if k != "info"}
    new_rest = {k: v for k, v in new.items() if k != "info"}
    old_info = {k: v for k, v in old["info"].items() if k != "version"}
    new_info = {k: v for k, v in new["info"].items() if k != "version"}
    contract_changed = old_rest != new_rest or old_info != new_info

    lines = [f"**Version:** `{old_version}` → `{new_version}`", ""]
    if not contract_changed:
        lines.append(
            "Nur die Versionsnummer hat sich geändert, Endpunkte und Schemas sind gleich."
        )
        return "\n".join(lines) + "\n", False

    lines += section("Neue Endpunkte", ops_added, used)
    lines += section("Entfernte Endpunkte", ops_removed, used)
    lines += section("Geänderte Endpunkte", ops_changed, used)
    lines += section("Neue Schemas", defs_added, set())
    lines += section("Entfernte Schemas", defs_removed, set())
    lines += section("Geänderte Schemas", defs_changed, set())
    if not any(
        (ops_added, ops_removed, ops_changed, defs_added, defs_removed, defs_changed)
    ):
        lines.append(
            "Änderungen nur ausserhalb von `paths` und `definitions`, siehe Diff."
        )
    return "\n".join(lines) + "\n", True


def set_output(**values: str) -> None:
    target = os.environ.get("GITHUB_OUTPUT")
    if not target:
        return
    with open(target, "a", encoding="utf-8") as fh:
        for key, value in values.items():
            fh.write(f"{key}={value}\n")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    summary_file = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    new = fetch_spec()
    new_text = normalize(new)
    old_text = SPEC_FILE.read_text(encoding="utf-8") if SPEC_FILE.exists() else None
    version = new["info"].get("version", "?")

    if old_text == new_text:
        print(f"Spec unverändert ({version})")
        set_output(changed="false", contract_changed="false", version=version)
        return

    old = json.loads(old_text) if old_text else None
    summary, contract_changed = summarize(old, new)
    SPEC_FILE.parent.mkdir(parents=True, exist_ok=True)
    SPEC_FILE.write_text(new_text, encoding="utf-8")
    print(summary)
    if summary_file:
        summary_file.write_text(summary, encoding="utf-8")
    set_output(
        changed="true",
        contract_changed=str(contract_changed).lower(),
        version=version,
    )


if __name__ == "__main__":
    main()
