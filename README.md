
![Installationen](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fanalytics.home-assistant.io%2Fcustom_integrations.json&query=%24.solarmanager.total&label=Installationen&color=41BDF5)
[![HACS](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://hacs.xyz)
[![Release](https://img.shields.io/github/v/release/Soardiac/ha-solarmanager)](https://github.com/Soardiac/ha-solarmanager/releases)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-%E2%89%A5%202026.9-41BDF5)](https://www.home-assistant.io)
[![Quality Scale](https://img.shields.io/badge/Quality%20Scale-Silver-C0C0C0)](https://developers.home-assistant.io/docs/core/integration-quality-scale/)
[![Tests](https://img.shields.io/github/check-runs/Soardiac/ha-solarmanager/main?nameFilter=Tests&label=Tests)](https://github.com/Soardiac/ha-solarmanager/actions/workflows/validate.yml)
[![Letzter Commit](https://img.shields.io/github/last-commit/Soardiac/ha-solarmanager)](https://github.com/Soardiac/ha-solarmanager/commits/main)
[![Lizenz](https://img.shields.io/github/license/Soardiac/ha-solarmanager)](LICENSE.txt)

> [!WARNING]
> **Ab v1.14.3 setzt die Integration Home Assistant 2026.9 oder neuer voraus.** Umgekehrt braucht HA Core 2026.9 und neuer zwingend v1.12.0 oder höher.

> [!NOTE]
> **v1.14.3 benennt um:** Der Integrationseintrag heißt danach „Solar Manager“ statt „Solarmanager &lt;smId&gt;“ bzw. „Solarmanager Local (&lt;IP&gt;)“, und doppelte Gateway-Geräte aus früheren Moduswechseln verschwinden. Entity-IDs, Historie und Automationen bleiben unverändert. Details unter [Update auf v1.14.3](#update-auf-v1143-ein-gateway-gerät-fester-name).

# Solar Manager – Home Assistant (Custom Integration)

> **Inoffiziell.** Die Firma Solar Manager AG ist für diesen Code nicht verantwortlich und bietet keinen Support dafür.

Bindet das [Solar Manager](https://www.solar-manager.ch/) Gateway in Home Assistant ein — wahlweise über die **Cloud-API** (voller Funktionsumfang) oder direkt über die **lokale REST-API** (nur Sensoren, kein Internet nötig).

- **Cloud-API**: [cloud.solar-manager.ch](https://external-web.solar-manager.ch/swagger) – voller Funktionsumfang inkl. Steuerung (Werte lesen und schreiben)
- **Lokale API**: `GET /v2/point` direkt am Gateway – nur Sensoren (Werte auslesen) möglich; kein Account nötig
- [**HA Quality Scale**](https://developers.home-assistant.io/docs/core/integration-quality-scale/rules/) (Selbsteinschätzung): Bronze ✓ · Silver 95 % (volle Testabdeckung in Arbeit) · Gold: alle anwendbaren Regeln umgesetzt (Repair-Issue für die E-Mail/Passwort-Migration; Discovery nicht anwendbar)

---
## Inhalt

- [Voraussetzungen](#voraussetzungen)
- [Installation](#installation)
- [Unterstützte Geräte](#unterstützte-geräte)
- [Einrichtung](#einrichtung)
  - [Cloud API Key erstellen](#cloud-api-key-erstellen)
  - [Cloud-Ergänzung im lokalen Modus](#cloud-ergänzung-optional)
  - [Neu konfigurieren](#neu-konfigurieren)
  - [Migration für bestehende Nutzer](#migration-für-bestehende-nutzer)
  - [Update auf v1.14.3](#update-auf-v1143-ein-gateway-gerät-fester-name)
- [Entitäten](#entitäten)
  - [Anlage](#anlage-site-level) · [Geräte](#geräte-per-device-dynamisch) · [Betriebsmodi](#steuerelemente--betriebsmodi-select) · [Parameter](#parameter-number)
- [Hinweise](#hinweise)
- [Anwendungsfälle](#anwendungsfälle)
- [Beispiele](#beispiele)
- [Fehlerbehebung](#fehlerbehebung)
- [Deinstallation](#deinstallation)
- [Issues & Beiträge](#issues--beiträge)
---
## Voraussetzungen

- Home Assistant ≥ 2026.9
- Solar Manager Gateway

**Cloud-Modus** (voller Funktionsumfang):
- Solar Manager Account
- Solar Manager ID (`smId`), im [Solar Manager Portal](https://web.solar-manager.ch/my-devices/) → Endkunden Information oder in der App unter Profil
- Cloud API Key (Profil → Cloud-API-Schlüssel) — empfohlen; alternativ E-Mail + Passwort

**Lokaler Modus** (Sensoren direkt vom Gateway):
- IP-Adresse des Gateways im lokalen Netzwerk
- Kein Account, kein Internet nötig
- Optional mit [Cloud-Ergänzung](#cloud-ergänzung-optional) für Steuerung, PV-Prognose und Generatorleistung: dann zusätzlich `smId` und Cloud API Key

---

## Installation

### Marketplace (empfohlen)

Ab Home Assistant 2026.11 ist HACS fest eingebaut und heisst **Marketplace**. Die Integration ist dort direkt verfügbar, ein benutzerdefiniertes Repository ist nicht mehr nötig.

**Einstellungen → Marketplace** → nach „Solar Manager" suchen → installieren. Bestehende HACS-Installationen werden beim ersten Start von Home Assistant 2026.11 automatisch übernommen.

**Home Assistant vor 2026.11:** In HACS nach „Solar Manager" suchen → installieren → Home Assistant neu starten.

### Manuell

Ordner `custom_components/solarmanager` in `<config>/custom_components/` kopieren, HA neu starten.

---

## Unterstützte Geräte

Die Integration kommuniziert über das **Solar Manager Gateway** als zentrale Einheit. Je nach Modus stehen unterschiedliche Entitäten zur Verfügung.

| Entitätstyp | Cloud | Lokal | Lokal + Cloud-Ergänzung |
|---|:---:|:---:|:---:|
| Echtzeit-Leistungssensoren (PV, Verbrauch, Netz, Batterie) | ✓ | ✓ ¹ | ✓ ¹ |
| Energie-Intervallwerte (Wh, per Default deaktiviert) | ✓ | ✓ | ✓ |
| Batterie-SOC, Geräteübersicht | ✓ | ✓ | ✓ |
| Gerätesensoren (Leistung, SOC, Temperatur, …) | ✓ | ✓ | ✓ |
| Verbindungsstatus pro Gerät | ✓ | ✓ | ✓ |
| Tages-Energiesensoren (PV, Verbrauch, Netz, Batterie) | ✓ | ✓ ² | ✓ ² |
| Tagesstatistiken (Autarkiegrad, Eigenverbrauchsquote) | ✓ | ✓ ² | ✓ ² |
| Betriebsmodi-Select (Wallbox, Batterie, …) | ✓ | – | ✓ ³ |
| Parameter-Number (SOC-Grenzen, Konstantstrom, …) | ✓ | – | ✓ ³ |
| Datetime-Entitäten (Ladeziel-Termin) | ✓ | – | ✓ ³ |
| PV-Prognose, Korrekturfaktor, Generatorleistung aus Solar Manager | ✓ | – | ✓ ³ |

> ¹ Netz Import/Export (W) liefert die lokale API nicht direkt — die Werte werden aus der Energiebilanz berechnet (cW + bcW − pW − bdW).
> ² Im lokalen Modus werden die Tages-Energiewerte durch Integration der Leistungswerte über die Zeit berechnet. Die Tageszähler überleben Neustarts und Reloads (Persistenz auf Disk).
> ³ Über die Solar-Manager-Cloud, gemessen wird weiterhin lokal. Siehe [Cloud-Ergänzung](#cloud-ergänzung-optional).

### Unterstützte Gerätetypen

Alle über das Gateway registrierten Geräte werden automatisch erkannt (Cloud und Lokal):

| Gerät | Sensoren | Steuerung |
|---|---|---|
| Batteriespeicher | SOC, Leistung | Eco-/Peak-Shaving-Parameter |
| Wallbox / Car Charger | Leistung, SOC | Lademodus, Konstantstrom, Ladeziel |
| V2X Wallbox | Leistung | Lademodus |
| Wärmepumpe / SG-Ready | Betriebszustand | Betriebsmodus |
| Warmwasserboiler | – | Betriebsmodus, Leistung |
| Smart Plug / Schalter | Schaltzustand | Schaltmodus |
| Wechselrichter | Leistung | Einspeisebegrenzung |
| Weitere Geräte | power / soc / temperature | – |

### Nicht unterstützt

- Geräte, die nicht über ein Solar Manager Gateway registriert sind

---

## Einrichtung

### Cloud API Key erstellen

> **Solar Manager stellt die Authentifizierung per E-Mail/Passwort ein.** Der Cloud API Key ist daher der empfohlene Weg — auch für Neueinrichtungen. E-Mail/Passwort funktioniert weiterhin, aber nur noch bis **30. Juni 2027**; danach ist ein Wechsel auf den API Key erforderlich (siehe [Migration für bestehende Nutzer](#migration-für-bestehende-nutzer)). Wer im Portal keinen Key erstellen kann, richtet die Integration bis dahin mit E-Mail und Passwort ein.

1. Im [Solar Manager Portal](https://web.solar-manager.ch/) → **Profil bearbeiten** → **Cloud-API-Schlüssel** → **API Schlüssel hinzufügen**
2. Neuen Key erstellen:
   - **Enddatum**: leer lassen (kein Ablaufdatum)
   - **Scopes**: alle vier aktivieren: `read`, `write`, `externalOverride:read`, `externalOverride:write`
   - **«Erneuerung erlauben»**: **NICHT** aktivieren — sonst muss der Key regelmässig in HA erneuert werden
3. Den generierten Token **sofort kopieren** — er ist nur direkt nach der Erstellung sichtbar und kann danach nicht mehr abgerufen werden
4. Den Token beim Einrichten der Integration in das Feld **Cloud API Key** einfügen

> **Hinweis:** Falls der Bereich «Cloud-API-Schlüssel» noch nicht sichtbar ist, Solar Manager Support kontaktieren — das Feature wird auf Anfrage freigeschaltet.

### Ersteinrichtung

Einstellungen → Geräte & Dienste → **Integration hinzufügen** → **Solar Manager**

Im ersten Schritt den **Verbindungsmodus** wählen:

#### Cloud-Modus

| Feld | Pflicht | Beschreibung |
|---|---|---|
| Solar Manager ID | Ja | Gateway-ID (`smId`) aus dem Portal |
| Cloud API Key | Ja¹ | Zuvor erstellter API Key (siehe oben) — empfohlener Weg |
| E-Mail | Ja¹ | Nur nötig, wenn kein API Key eingetragen wird |
| Passwort | Ja¹ | Nur nötig, wenn kein API Key eingetragen wird |

> ¹ Als Anmeldung genügt **eines von beidem**: entweder der API Key **oder** E-Mail + Passwort. Wird der API Key eingetragen, hat er Vorrang und E-Mail/Passwort bleiben ungenutzt. Fehlt beides, bricht die Einrichtung mit einem Hinweis ab. Ohne API Key erscheint nach der Einrichtung dauerhaft ein Reparatur-Hinweis auf die Abschaltung am 30. Juni 2027.

#### Lokaler Modus

| Feld | Pflicht | Beschreibung |
|---|---|---|
| IP-Adresse / Hostname | Ja | Gateway-IP im lokalen Netzwerk (z. B. `192.168.1.100`) |
| Protokoll | Ja | `http` oder `https` gemäss Gateway-Einstellungen (Standard: `http`) |
| API Key | Nein | Lokaler API Key falls am Gateway konfiguriert (`X-API-Key`-Header) |

Die Integration testet beim Einrichten direkt die Verbindung (`GET /v2/point`) und meldet einen Fehler, wenn das Gateway nicht erreichbar ist. Bei HTTPS wird das selbst-signierte Zertifikat des Gateways akzeptiert.
> **Lokale API muss am Gateway aktiviert sein.** Antwortet das Gateway nicht auf `http://<gateway-ip>/v2/point`, ist die lokale API vermutlich ausgeschaltet. Solar-Manager-Kunden aktivieren sie im [Solar Manager Portal](https://web.solar-manager.ch/) unter Einstellungen → Lokale API.
>
> **Rebrands (z. B. Helion ONE):** Kunden von Partner-Marken haben oft keinen Zugang zum Solar Manager Portal und finden die Option in der App des Anbieters nicht. Am besten zuerst beim Support des Anbieters nachfragen, ob er die lokale API freischaltet. Ein Community-Nutzer hat einen inoffiziellen Weg über die Solar-Manager-API beschrieben, siehe [Discussion #34](https://github.com/Soardiac/ha-solarmanager/discussions/34). Dieser Weg wird von dieser Integration nicht unterstützt (muss also manuell vorgenommen werden) und erfolgt auf eigenes Risiko; er kann jederzeit nicht mehr funktionieren.

#### Cloud-Ergänzung (optional)

Der lokale Modus lässt sich um die Solar-Manager-Cloud ergänzen: beim Einrichten über die Checkbox **„Cloud-Ergänzung“**, beim Wechsel von Cloud auf Lokal direkt im selben Schritt (siehe [Neu konfigurieren](#neu-konfigurieren)) oder später jederzeit unter Konfigurieren → **Optionen**. Standardmässig ist sie aus. Danach fragt die Integration `smId` und **Cloud API Key** ab (E-Mail/Passwort wird hier nicht unterstützt) und prüft die Zugangsdaten.

- **Lokal bleibt alles, was lokal geht:** Leistungswerte, Gerätesensoren und Tageszähler kommen weiterhin direkt vom Gateway, im eingestellten Intervall.
- **Über die Cloud laufen:**
  - alle Steuerbefehle (Betriebsmodi, Parameter, Ladeziel-Termine)
  - die Daten, die es nur in der Cloud gibt: die aktuellen Geräte-Einstellungen (Istwerte der Steuerelemente, jede Minute), die [PV-Prognose](#pv-prognose-cloud-modus-oder-cloud-ergänzung) (alle 30 Minuten) und die [Generatorleistung](#pv-generatorleistung-optionen) (alle 6 Stunden)
- **Ist die Option aus, gibt es keinerlei Cloud-Verkehr.**
- **Fällt die Cloud aus**, laufen alle lokalen Werte weiter. Cloud-Werte bleiben auf dem letzten Stand, Steuerbefehle melden einen Fehler. Lehnt die Cloud den API Key ab, erscheint eine Reparatur-Meldung; den neuen Key trägt man in den Optionen ein (leeres Key-Feld behält den gespeicherten Key).
- **Ausschalten** stoppt jeden Cloud-Verkehr. `smId` und API Key bleiben gespeichert, damit beim erneuten Einschalten nur noch bestätigt werden muss (leeres Key-Feld = gespeicherten Key verwenden). Steuer- und Prognose-Entitäten sind ausgeschaltet nicht verfügbar; beim erneuten Einschalten werden dieselben Entity-IDs wiederverwendet.

> **Hinweis:** Zugangsdaten, `smId`, Host, Protokoll — und auch der Verbindungsmodus selbst (Cloud ↔ Lokal) — lassen sich jederzeit ohne Neueinrichtung ändern (siehe [Neu konfigurieren](#neu-konfigurieren)).

### Neu konfigurieren

Einstellungen → Geräte & Dienste → **Solar Manager** → `⋮` → **Neu konfigurieren**

- **Cloud**: E-Mail, Passwort, `smId` und API Key ändern — leere Felder behalten die gespeicherten Werte. Beim Wechsel der `smId` bleiben die Entitäten erhalten.
- **Lokal**: IP-Adresse/Hostname, Protokoll und API Key ändern (z. B. nach einem IP-Wechsel des Gateways). Eine eingeschaltete Cloud-Ergänzung bleibt dabei erhalten.
- **Wechsel Cloud ↔ Lokal**: Im ersten Schritt von „Neu konfigurieren" den anderen Modus auswählen. Die Zugangsdaten des bisherigen Modus bleiben im Hintergrund gespeichert, beim Zurückwechseln sind sie vorbelegt (leere Key- und Passwort-Felder übernehmen die gespeicherten Werte). Sensoren und Geräte behalten ihre bestehenden Entity-IDs (Historie bleibt erhalten).
  - **Cloud → Lokal:** Im selben Formular lässt sich die [Cloud-Ergänzung](#cloud-ergänzung-optional) gleich mit einschalten (vorausgewählt). Lief der Cloud-Modus mit API Key, wird er übernommen und der Wechsel ist mit einem Schritt erledigt; lief er mit E-Mail/Passwort, fragt die Integration noch nach einem API Key.
  - **Lokal → Cloud:** `smId` und API Key einer Cloud-Ergänzung sind vorbelegt.

Das Gateway-Gerät „Solar Manager“ bleibt bei allen Änderungen dasselbe, auch beim Moduswechsel und bei einer neuen IP. Name, Bereich und Geräte-Trigger in Automationen bleiben also erhalten. Auch der Name des Integrationseintrags ändert sich nicht. Die aktuelle `smId` bzw. IP steht als Seriennummer auf der Geräteseite.

  > **Achtung beim Wechsel auf Lokal:** Betriebsmodi, Parameter und Ladeziel-Termine (Select/Number/Datetime-Entitäten) sowie die PV-Prognose brauchen die Cloud. Im lokalen Modus gibt es sie nur mit eingeschalteter [Cloud-Ergänzung](#cloud-ergänzung-optional) (Optionen). Ohne sie sind sie nicht verfügbar — **Skripte, Automationen und Dashboards, die diese Steuerelemente verwenden, funktionieren dann nicht mehr.** Mit der Cloud-Ergänzung oder beim Zurückwechseln zu Cloud werden dieselben Entity-IDs wiederverwendet.

Die neuen Werte werden vor dem Speichern gegen die API validiert; danach lädt die Integration automatisch neu.

### Migration für bestehende Nutzer

Wer die Integration bisher mit E-Mail/Passwort betrieben hat, kann jederzeit auf den API Key wechseln. Solange kein API Key gesetzt ist, zeigt Home Assistant unter Einstellungen → System → **Reparaturen** proaktiv eine Karte an, die direkt in den Reauth-Dialog führt.

1. API Key wie oben beschrieben erstellen
2. In HA: Einstellungen → Geräte & Dienste → **Solar Manager** → **Neu authentifizieren**
3. API Key eintragen — E-Mail/Passwort-Felder können leer bleiben
4. Bestätigen — die Integration lädt neu und nutzt ab sofort den API Key

### Update auf v1.14.3: ein Gateway-Gerät, fester Name

**Voraussetzung:** Home Assistant 2026.9 oder neuer. Auf älteren Versionen bitte bei v1.14.2 bleiben.

Beim ersten Start nach dem Update stellt die Integration einmalig um. Dafür ist nichts zu tun:

- **Ein Gateway-Gerät:** Bisher legte jeder Wechsel Cloud ↔ Lokal und jede neue Gateway-IP ein zusätzliches Gerät „Solar Manager“ an; das alte blieb leer zurück. Ab v1.14.3 hängt das Gerät fest am Integrationseintrag. Das aktive Gerät behält seine Geräte-ID, seinen Namen, seinen Bereich und die Automationen, die es verwenden. Leere Überbleibsel früherer Wechsel werden entfernt.
- **Fester Name des Eintrags:** Unter Einstellungen → Geräte & Dienste heißt der Eintrag jetzt **„Solar Manager“**, unabhängig vom Modus. Bisher hieß er „Solarmanager &lt;smId&gt;“ bzw. „Solarmanager Local (&lt;IP&gt;)“ und wechselte bei jedem Moduswechsel. Wer den Eintrag selbst umbenannt hat, behält seinen Namen; „Neu konfigurieren“ überschreibt ihn nicht mehr.
- **Unverändert:** Entity-IDs, Historie, Langzeitstatistiken, Energie-Dashboard und Automationen, die auf Entitäten verweisen.

Wer zwei Gateways eingebunden hat, sieht bei neu eingerichteten Einträgen zweimal „Solar Manager“ und kann sie über `⋮` → **Umbenennen** unterscheiden.

> **Zurück auf eine ältere Version:** Ein Downgrade auf v1.14.2 oder älter legt das Gateway-Gerät erneut an. Wer zurück will, sollte ein vor dem Update erstelltes Backup wiederherstellen.

### Update-Intervall (Optionen)

Nach der Einrichtung: Konfigurieren → **Optionen** → Scan-Intervall in Sekunden (Standard: **10 s**).  
Tagesstatistiken werden alle **5 Minuten** neu geladen. Geräte-Metadaten (Modi, Parameter) werden höchstens alle **60 Sekunden** aktualisiert — nach einem Schreibbefehl aus HA jedoch sofort.

### Geräte mit gleichem Tag zusammenfassen (Optionen)

In Solar Manager lassen sich zusammengehörige Geräte mit demselben Tag versehen, z. B. „Boiler“ für den Warmwasserboiler, seinen Temperaturfühler und die Energiemessung. Mit Konfigurieren → **Optionen** → „Geräte mit gleichem Tag zusammenfassen“ erscheint dafür in Home Assistant **ein** Gerät statt drei.

- **Standard:** Bei neu eingerichteten Einträgen mit Cloud eingeschaltet, sonst ausgeschaltet.
- **Was zusammengefasst wird:** Messgeräte (Energiemessung, Unterzähler, Temperaturfühler, Eingänge) wandern zum Gerät mit demselben Tag. Ihre Entitäten tragen das Modell im Namen, z. B. „Temperatur (Shelly)“.
- **Was getrennt bleibt:** Geräte ohne Tag sowie Tags ohne eindeutiges Hauptgerät, z. B. zwei Smart Plugs mit dem Tag „Garten“.
- **Unverändert:** Entity-IDs, Historie und Automationen, die auf Entitäten verweisen. Beim Ausschalten kommen die einzelnen Geräte samt Name und Bereich zurück.
- **Tag-Änderungen** in Solar Manager wirken nach dem Neuladen der Integration.
- **Lokaler Modus:** Nur mit [Cloud-Ergänzung](#cloud-ergänzung-optional), die lokale API liefert keine Tags. Der Schalter steht dort im zweiten Schritt bei den Cloud-Zugangsdaten.

> **Achtung:** Automationen, die ein Messgerät direkt als **Gerät** verwenden (statt einer Entität), müssen nach dem Einschalten angepasst werden. Entitäten ohne eigenen Bereich übernehmen den Bereich des Hauptgeräts.

### PV-Generatorleistung (Optionen)

Trigger und Conditions zum Einspeiselimit (siehe [Beispiele](#einspeiselimit-und-abregelung-trigger-und-conditions)) rechnen mit der installierten PV-Generatorleistung in kWp, also der **Summe der Modulleistung laut Anlagendokumentation**. Die Leistung des Wechselrichters ist dafür nicht massgebend.

- **Cloud-Modus:** Der Wert stammt aus Solar Manager (Konfiguration → „DC-Leistung“) und wird alle 6 Stunden geladen. Dort ist allerdings oft die Wechselrichter-Leistung eingetragen. Am besten korrigiert man den Wert direkt in Solar Manager, davon profitiert vermutlich auch die Solar-Manager-Prognose.
- **Abweichender Wert:** Konfigurieren → **Optionen** → „PV-Generatorleistung (kWp)“. Ein Wert hier hat Vorrang. Ist das Feld leer, gilt wieder der Wert aus Solar Manager.
- **Lokaler Modus:** Mit [Cloud-Ergänzung](#cloud-ergänzung-optional) wie im Cloud-Modus aus Solar Manager. Ohne sie kennt die lokale API den Wert nicht, er muss in den Optionen eingetragen werden.

Mit welchem Wert gerechnet wird, zeigt der Diagnose-Sensor **PV-Generatorleistung** (Attribut `source`: `option` oder `solar_manager`).

### Erneute Authentifizierung

Wenn HA einen Auth-Fehler erkennt (abgelaufene Zugangsdaten oder Passwortänderung), erscheint automatisch eine Benachrichtigung. Über den Link darin können die Zugangsdaten aktualisiert werden — ohne die Integration zu löschen.

---

## Entitäten

### Anlage (Site-Level)

Alle Werte beziehen sich auf die gesamte Anlage.

#### Echtzeit-Leistung

| Entität | Einheit | Beschreibung |
|---|---|---|
| PV-Leistung | W | Aktuelle Erzeugungsleistung |
| Hausverbrauch | W | Aktueller Gesamtverbrauch |
| Batterie-Leistung | W | Positiv = Laden, negativ = Entladen |
| Netz Import | W | Bezug aus dem Netz |
| Netz Export | W | Einspeisung ins Netz |
| Netzleistung | W | Positiv = Bezug, negativ = Einspeisung |
| PV-Überschuss | W | PV-Leistung − Hausverbrauch − Batterie-Leistung; positiv = Überschuss |

#### Energie-Intervallwerte

Rohwerte des letzten Stream-Intervalls (≈ 10 s); Klasse `measurement`. Für Dashboards ungeeignet, daher **per Default deaktiviert** — die Tages-Energiesensoren unten sind die richtige Wahl fürs Energie-Dashboard.

| Entität | Einheit | Beschreibung |
|---|---|---|
| PV-Energie (Intervall) | Wh | PV-Ertrag im letzten Intervall |
| Verbrauch (Intervall) | Wh | Verbrauch im letzten Intervall |
| Netzbezug (Intervall) | Wh | Netzbezug im letzten Intervall |
| Netzeinspeisung (Intervall) | Wh | Einspeisung im letzten Intervall |
| Batterie geladen (Intervall) | Wh | Geladene Energie im letzten Intervall |
| Batterie entladen (Intervall) | Wh | Entladene Energie im letzten Intervall |

#### Tages-Energie und Statistiken

Klasse `total_increasing` — direkt im Energie-Dashboard verwendbar. Quelle im Cloud-Modus: `/v1/statistics/gateways` (alle 5 Minuten aktualisiert); im lokalen Modus werden die Werte aus den Leistungsdaten integriert bzw. aus den Intervallwerten summiert. Alle Tageszähler überleben Neustarts und Reloads.

| Entität | Einheit | Cloud | Lokal | Beschreibung |
|---|---|:---:|:---:|---|
| PV Tageserzeugung | Wh | ✓ | ✓ | Gesamterzeugung des heutigen Tages |
| Verbrauch heute | Wh | ✓ | ✓ | Gesamtverbrauch des heutigen Tages |
| Eigenverbrauch heute | Wh | ✓ | ✓ | Direkt selbst genutzter PV-Strom |
| Netzbezug heute | Wh | ✓ | ✓ | Aus dem Netz bezogene Energie |
| Netzeinspeisung heute | Wh | ✓ | ✓ | Ins Netz eingespeiste Energie |
| Batterie geladen heute | Wh | ✓ | ✓ | In die Batterie geladene Energie |
| Batterie entladen heute | Wh | ✓ | ✓ | Aus der Batterie entnommene Energie |
| Eigenverbrauchsquote | % | ✓ | – | Anteil PV-Strom, der selbst verbraucht wurde |
| Autarkiegrad | % | ✓ | – | Anteil des Verbrauchs, der aus PV/Batterie gedeckt wurde |

#### PV-Prognose (Cloud-Modus oder Cloud-Ergänzung)

Die Prognose von Solar Manager (`/v3/users/{smId}/data/forecast`, 15-Minuten-Raster für die nächsten 3 Tage) wird alle 30 Minuten geladen. Neben dem erwarteten Wert liefert Solar Manager ein Unsicherheitsband. Jeder Prognose-Sensor hat deshalb die Attribute `min` und `max`. Die lokale API kennt keine Prognose; im lokalen Modus gibt es diese Sensoren nur mit [Cloud-Ergänzung](#cloud-ergänzung-optional).

Ein Prognosepunkt der API beschreibt die 15 Minuten *vor* seinem Zeitstempel, so wie die Energie-Intervallwerte im Stream. In den Attributen (`forecast[].t`, `time`) steht dagegen der Beginn des Intervalls, so wie Diagramme es erwarten. Diese Zeiten liegen also 15 Minuten vor den Zeitstempeln der API.

| Entität | Einheit | Beschreibung |
|---|---|---|
| PV-Prognose jetzt | W | Erwartete Leistung im aktuellen 15-Minuten-Intervall. Attribut `forecast`: Verlauf der nächsten 48 h als Liste `{t, w, min, max}` (z. B. für ApexCharts), wird nicht im Recorder gespeichert |
| PV-Prognose in 15 min / in 30 min | W | Erwartete Leistung im Intervall in 15 bzw. 30 Minuten |
| PV-Prognose heute | Wh | Erwartete Erzeugung des ganzen Tages. Attribut `complete`: `false`, wenn die Zeitreihe nicht den ganzen Tag abdeckt (z. B. nach einem Neustart am Nachmittag) |
| PV-Prognose Rest heute | Wh | Erwartete Erzeugung von jetzt bis Mitternacht |
| PV-Prognose morgen | Wh | Erwartete Erzeugung des morgigen Tages |
| PV-Prognose Spitze heute | W | Höchste erwartete Leistung heute, Attribut `time` = Beginn des Intervalls |
| PV-Prognose Spitze Zeitpunkt | Zeitstempel | Zeitpunkt der höchsten erwarteten Leistung heute |

Die Energie-Prognosen haben bewusst keine `state_class`: Eine Prognose ist kein Zähler und gehört nicht in die Langzeitstatistik.

**Energie-Dashboard:** Unter *Einstellungen → Dashboards → Energie → Solarmodule → Prognose* den Eintrag „Solar Manager“ auswählen. Das Dashboard zeigt dann die erwartete Erzeugung als gestrichelte Linie.

**Korrekturfaktor (experimentell, Diagnose):** Die Prognose von Solar Manager reagiert nicht auf die gemessene Leistung. An trüben Tagen liegt sie oft den ganzen Tag zu hoch, bei viel Sonne eher zu tief. Zwei Diagnose-Sensoren zeigen, wie gross die Abweichung ist:

| Entität | Einheit | Beschreibung |
|---|---|---|
| Prognose-Korrekturfaktor | – | Gemessene ÷ prognostizierte PV-Energie der letzten 2 Stunden. Gezählt werden nur Viertelstunden, in denen die Prognose mindestens 5 % der [Generatorleistung](#pv-generatorleistung-optionen) beträgt (ohne Generatorleistung: 300 W) und die vollständig gemessen wurden. Unbekannt bei weniger als 3 solchen Viertelstunden. Begrenzt auf 0,1–3. Attribute: `day_factor` (seit Mitternacht), Anzahl Viertelstunden, Energie gemessen/prognostiziert |
| PV-Prognose jetzt (korrigiert) | W | „PV-Prognose jetzt“ × Korrekturfaktor. Ohne Faktor gleich der Originalprognose. Attribute `factor` und `uncorrected` |

Die Sensoren dienen vorerst zum Vergleich der Kurven, z. B. „PV-Prognose jetzt“, „PV-Prognose jetzt (korrigiert)“ und „PV-Leistung“ in einem Verlaufsdiagramm. Alle anderen Prognose-Sensoren, das Energie-Dashboard und die Conditions verwenden weiterhin die Originalprognose. Achtung: Bei einer Abregelung misst man weniger, als das Wetter hergäbe, dann ist auch der Faktor zu tief.

#### Sonstige Anlage-Sensoren

| Entität | Einheit | Beschreibung |
|---|---|---|
| Batterie-SOC | % | Aktueller Ladestand der Batterie |
| Geräte (Stream-Übersicht) | – | Anzahl der vom Stream gemeldeten Geräte inkl. Rohdaten-Attributen. Diagnose-Sensor, **per Default deaktiviert** |
| PV-Generatorleistung | kWp | Generatorleistung, mit der Trigger und Conditions zum Einspeiselimit rechnen. Attribut `source` zeigt die Herkunft (`option` / `solar_manager`). Diagnose-Sensor, siehe [PV-Generatorleistung](#pv-generatorleistung-optionen) |

---

### Geräte (Per-Device, dynamisch)

Pro Gerät werden automatisch Sensoren erstellt, wenn das entsprechende Feld im Stream vorhanden ist. **Neue Geräte werden zur Laufzeit erkannt** — ein Reload oder Neustart ist nicht mehr nötig.

| Sensor | Einheit | Geräteklasse | Bedingung |
|---|---|---|---|
| Leistung | W | Leistung | Feld `power` vorhanden |
| SOC | % | Batterie | Feld `soc` vorhanden |
| Temperatur | °C | Temperatur | Feld `temperature` vorhanden |
| Aktivstatus | – | – | Feld `activeDevice` (1=aktiv/laden, 0=aus, −1=entladen) |
| Tagesverbrauch | Wh | Energie | Feld `iWhTotal` vorhanden |
| Tageseinspeisung | Wh | Energie | Feld `eWhTotal` vorhanden |
| Betriebszustand | – | – | Feld `operationState` (Wärmepumpe) |
| Schaltzustand | – | – | Feld `switchState` vorhanden |
| Heizungskorrektur | – | – | Feld `heatingAdjustment` vorhanden |
| Restreichweite | km | – | Feld `remainingRange` vorhanden |
| Aussentemperatur | °C | Temperatur | Feld `temperatureOutside` (z. B. Wärmepumpe) |
| Vorlauftemperatur | °C | Temperatur | Feld `temperatureSupply` (z. B. Wärmepumpe) |
| Rücklauftemperatur | °C | Temperatur | Feld `temperatureReturn` (z. B. Wärmepumpe) |
| Innentemperatur | °C | Temperatur | Feld `temperatureInside` (z. B. Wärmepumpe) |
| Strom L1 / L2 / L3 | A | Strom | Felder `currentL1`–`currentL3`, **per Default deaktiviert** |
| Spannung L1 / L2 / L3 | V | Spannung | Felder `voltageL1`–`voltageL3`, **per Default deaktiviert** |
| Sollleistung | W | Leistung | Feld `targetPower`, **per Default deaktiviert** |
| Sollstrom | A | Strom | Feld `targetCurrent`, **per Default deaktiviert** |
| Soll-Phasen | – | – | Feld `targetPhases`, **per Default deaktiviert** |
| Verbrauch / Einspeisung (Intervall) | Wh | – | Felder `iWh` / `eWh`, **per Default deaktiviert** |
| Letzte Datenaktualisierung | – | Zeitstempel | Feld `updatedAt`, Diagnose, **per Default deaktiviert** |

> Welche Felder ein Gerät liefert, hängt vom Gerätetyp und der Anbindung ab. Die Rohwerte
> `mode`, `limitType`, `percent` und `targetPercent` haben (noch) keinen eigenen Sensor, weil
> ihre Bedeutung je Gerätetyp unterschiedlich ist; sie erscheinen als Attribute im
> Diagnose-Sensor „Geräte (Stream-Übersicht)“.

> **Tagesverbrauch / Tageseinspeisung:** Die Stream-Felder `iWhTotal`/`eWhTotal` sind kumulative
> Zählerstände, die über Tage hinweg weiterlaufen. Die Integration summiert deren Zuwächse und
> setzt die Summe um Mitternacht auf 0 — die Sensoren starten also jeden Tag wieder bei null.
> Der Zwischenstand wird zusammen mit den übrigen Tageszählern gespeichert und übersteht Neustart
> und Reload.
>
> Nicht plausible Sprünge des Zählers zählen dabei nicht mit: ein Rückwärtssprung (Zählerreset im
> Gerät) und ein Zuwachs, der mehr Leistung erfordern würde, als ein Hausgerät aufnehmen kann.
> Letzteres tritt auf, wenn der Stream kurzzeitig `0` meldet und danach wieder den Gesamtstand —
> ohne diese Prüfung landet der komplette Lebenszähler als Tagesverbrauch in der HA-Statistik.

#### Binärsensor: Verbindung

Pro Gerät mit `signal`-Feld: **Ein** = `connected`, **Aus** = getrennt (Diagnose-Kategorie).

---

### Steuerelemente – Betriebsmodi (Select)

Pro Gerät ein Haupt-Modus-Select. Die Optionen hängen vom Gerätetyp ab.

#### Batterie

| Wert | Modus |
|---|---|
| 0 | Standard |
| 1 | Eco |
| 2 | Peak-Shaving |
| 3 | Manuell |
| 4 | Tarif-Optimiert |
| 5 | Standard (aktiv) |
| 6 | Aria |

Zusätzlich: **Manuell Richtung** (Select) — Laden / Entladen / AUS

#### Wallbox / Car Charger

Gerätetypen: `car`, `car charger`, `carcharger`, `car charging`, `carcharging`, `ocpp charger`, `wallbox`

| Wert | Modus |
|---|---|
| 0 | Immer laden |
| 1 | Nur Solar |
| 2 | Solar & Tarif |
| 3 | Nie laden |
| 4 | Konstanter Strom |
| 5 | Minimal & Solar |
| 6 | Ladeziel (kWh) |
| 7 | Ladeziel (SoC) |
| 8 | Aria |

#### V2X

| Wert | Modus |
|---|---|
| 0 | Immer laden |
| 1 | Solar-Optimiert |
| 2 | Solar & Tarif |
| 3 | Manuell |
| 4 | Ziel-SOC |

#### Wärmepumpe

Gerätetypen: `heat pump`, `heatpump`, `sg ready switch`

| Wert | Modus |
|---|---|
| 0 | Kein Modus |
| 1 | EIN |
| 2 | AUS |
| 3 | Nur Solar |
| 4 | Solar & Tarif |
| 5 | Keine Steuerung |
| 6 | Normalbetrieb |
| 7 | OEM 14 |
| 8 | Aria |

#### Warmwasser

| Wert | Modus |
|---|---|
| 1 | EIN |
| 2 | AUS |
| 3 | Nur Solar |
| 4 | Solar & Tarif |
| 5 | Keine Steuerung |
| 6 | ECO |
| 7 | Aria |

#### Smart Plug

| Wert | Modus |
|---|---|
| 1 | EIN |
| 2 | AUS |
| 3 | Nur Solar |
| 4 | Solar & Tarif |
| 5 | Keine Steuerung |

#### Schalter

| Wert | Modus |
|---|---|
| 0 | Kein Modus |
| 1 | EIN |
| 2 | AUS |
| 3 | Nur Solar |
| 4 | Solar & Tarif |
| 5 | Keine Steuerung |

---

### Parameter (Number)

Einstellbare Werte pro Gerät. Die Werte wirken jeweils nur, wenn der passende Modus aktiv ist — das ist die Logik von Solar Manager, nicht von HA.

#### Wechselrichter

| Parameter | Einheit | Bereich |
|---|---|---|
| Einspeisebegrenzung | % | 0 – 100 |

#### Batterie – Eco-Limits

| Parameter | Einheit | Bereich |
|---|---|---|
| Eco Entlade-Limit | % | 0 – 100 |
| Eco Morgen-Limit | % | 0 – 100 |
| Eco Lade-Limit | % | 0 – 100 |

#### Batterie – Allgemeine SOC-Grenzen

| Parameter | Einheit | Bereich |
|---|---|---|
| SOC-Obergrenze | % | 0 – 100 |
| SOC-Untergrenze | % | 0 – 100 |

#### Batterie – Peak-Shaving

| Parameter | Einheit | Bereich | Schritt |
|---|---|---|---|
| Netzlimit | W | 0 – 20 000 | 100 |
| Nachladepower | W | 0 – 20 000 | 100 |
| SOC-Entladegrenze | % | 0 – 100 | 1 |
| SOC-Maximum | % | 0 – 100 | 1 |

#### Batterie – Manuell

| Parameter | Einheit | Bereich | Schritt |
|---|---|---|---|
| Ladeleistung | W | 0 – 20 000 | 100 |
| Entladeleistung | W | 0 – 20 000 | 100 |

#### Batterie – Tarif-Optimiert

| Parameter | Einheit | Bereich | Schritt |
|---|---|---|---|
| Preislimit | CHF/kWh | 0 – 2,00 | 0,01 |
| SOC-Maximum | % | 0 – 100 | 1 |

#### Wallbox / Car Charger

| Parameter | Einheit | Bereich | Modus |
|---|---|---|---|
| Konstantstrom | A | 6 – 32 | Konstanter Strom |
| Ladeziel SOC | % | 0 – 100 | Ladeziel (SoC) |
| Ladeziel SOC Maximum | % | 0 – 100 | Ladeziel (SoC) |
| Ladeziel SOC Termin | Datum/Zeit | ISO-Datetime | Ladeziel (SoC) |
| Ladeziel kWh Menge | kWh | 1 – 100 | Ladeziel (kWh) |
| Ladeziel kWh Maximum | kWh | 0 – 100 | Ladeziel (kWh) |
| Ladeziel kWh Termin | Datum/Zeit | ISO-Datetime | Ladeziel (kWh) |

#### Warmwasser

| Parameter | Einheit | Bereich |
|---|---|---|
| Leistung | % | 0 – 100 |

#### Priorität (alle Verbraucher)

Solar Manager verteilt den PV-Überschuss nach einer Prioritätsliste (im Web/App per Drag & Drop). Jeder Verbraucher – Batterie, Wallbox, Wärmepumpe, Smart Plug usw. – erhält die Entität **Priorität** (Konfiguration, 1 = zuerst bedient, bis Anzahl Verbraucher). Wird ein Gerät auf Position N gesetzt, fügt Solar Manager es dort ein und nummeriert die übrigen Geräte automatisch neu. Wechselrichter, Smart Meter und Fahrzeuge sind nicht Teil der Liste.

---

## Hinweise

- **Modi und Parameter**: Parameter greifen in HA immer, werden von Solar Manager aber nur im jeweils passenden Modus berücksichtigt (z. B. Konstanter Strom nur im Modus „Konstanter Strom").
- **Gerätetypen**: Werden automatisch aus der API erkannt. Unbekannte Typen bekommen keine Steuerentitäten, aber alle verfügbaren Sensoren.
- **Zweisprachig**: Entitätsnamen folgen der HA-Sprache (Deutsch und Englisch enthalten). Die **Optionen** der Modus-Selects (z. B. „Nur Solar") sind bewusst feste Werte, damit Automationen sprachunabhängig stabil bleiben.
- **Batterie-Schreibschutz**: Batterie-Einstellungen werden immer als vollständiges Settings-Objekt geschrieben (read-modify-write). Direkt nach dem Start — bevor die Geräte-Metadaten geladen sind — wird ein Schreibversuch mit einer Fehlermeldung abgelehnt, statt fremde Felder auf Werks-Defaults zurückzusetzen. Ein paar Sekunden warten und erneut versuchen.
- **Cloud-Abhängigkeit (Cloud-Modus)**: Bei Cloud-Ausfall sind alle Werte nicht verfügbar. Der Lokale Modus ist davon nicht betroffen; mit Cloud-Ergänzung fallen dort nur Steuerung und Cloud-Daten aus. Ein transient abgelaufener Token wird automatisch erneuert, ohne dass eine Reauth-Aufforderung erscheint.
- **Modus-Wechsel Cloud ↔ Lokal**: Jederzeit über **Neu konfigurieren** möglich, ohne die Integration zu löschen — Entity-IDs, Historie und das Gateway-Gerät bleiben erhalten (siehe [Neu konfigurieren](#neu-konfigurieren)).
- **API-Doku**: [Swagger](https://external-web.solar-manager.ch/swagger)

---

## Anwendungsfälle

- **PV-Überschuss nutzen**: Gerät (Wallbox, Smart Plug, Boiler) automatisch einschalten, sobald die PV-Leistung den Hausverbrauch übersteigt.
- **Batterie schonen**: Automationen nur ausführen, wenn der Batterie-SOC über einem Schwellwert liegt — verhindert ungewollte Tiefentladung.
- **Tages-Dashboard**: Autarkiegrad und Eigenverbrauchsquote auf einem HA-Dashboard visualisieren und historisch verfolgen.
- **Lastspitzen vermeiden**: Bei hohem Netzbezug eine Benachrichtigung senden oder steuerbare Lasten reduzieren.
- **Anwesenheitsbasiertes Laden**: Wallbox-Lademodus wechseln, wenn jemand nach Hause kommt und SOC unter 50 % liegt.

---

## Beispiele

### Nativer Trigger/Condition: PV-Überschuss (ab HA 2026.7)

Seit HA 2026.7 können Integrationen eigene Trigger/Conditions anbieten (siehe
[Release-Notes](https://www.home-assistant.io/blog/2026/07/01/release-20267/)). Solar Manager
liefert damit `solarmanager.surplus_available` (Trigger) und `solarmanager.is_surplus_present`
(Condition) — beide berechnen den Überschuss (PV-Leistung − Hausverbrauch − Batterie-Leistung)
selbst und bringen einen eingebauten `for`-Debounce (Default 2 Minuten) mit, damit eine einzelne
Wolkenlücke nicht sofort auslöst. Das ersetzt das `numeric_state`-Beispiel weiter unten, ohne dass
man wissen muss, dass negative Netzleistung Einspeisung bedeutet:

```yaml
automation:
  alias: "Wallbox Solar-Modus bei PV-Überschuss"
  trigger:
    - trigger: solarmanager.surplus_available
      target:
        device_id: <device_id des Solar-Manager-Geräts>
      options:
        threshold: 500  # W
        for: "00:02:00"
  action:
    - action: select.select_option
      target:
        entity_id: select.meine_wallbox_modus
      data:
        option: "Nur Solar"
```

Status: experimenteller Spike — Details siehe [Issues](https://github.com/Soardiac/ha-solarmanager/issues).

### Einspeiselimit und Abregelung (Trigger und Conditions)

Für Anlagen mit Einspeiselimit (z. B. 60 % der Generatorleistung), Hintergrund in
[Discussion #23](https://github.com/Soardiac/ha-solarmanager/discussions/23). Alle drei Bausteine
rechnen mit der [PV-Generatorleistung](#pv-generatorleistung-optionen). Fehlt diese, löst der Trigger
nie aus, und die Conditions sind „unbekannt“.

- **Trigger `solarmanager.generator_share_reached`: „Anteil der Generatorleistung erreicht“.**
  Er löst einmal aus, sobald die Netzeinspeisung (`source: feed_in`) oder die PV-Produktion
  (`source: production`) für `for` mindestens `percent` % der Generatorleistung erreicht. Erneut
  auslösen kann er erst, nachdem der Wert wieder unter die Schwelle gefallen ist.
- **Condition `solarmanager.is_power_above_generator_share`: „Leistung über Anteil der Generatorleistung“.**
  Dieselbe Prüfung als Bedingung: wahr, solange der Wert seit `for` über der Schwelle liegt.
  Schaltet man bei erreichtem Limit einen Verbraucher ein, sinkt die Einspeisung, und eine reine
  Einspeise-Prüfung wäre sofort wieder falsch. Die Produktion sinkt dagegen nicht, sie steigt sogar,
  weil weniger abgeregelt wird. Deshalb: mit `feed_in` einschalten, mit `production` entscheiden,
  ob das Gerät weiterläuft.
- **Condition `solarmanager.is_curtailment_expected_today`: „Heute Abregelung zu erwarten“** (Cloud-Modus oder Cloud-Ergänzung).
  Die Bedingung ist wahr, wenn die [PV-Prognose](#pv-prognose-cloud-modus-oder-cloud-ergänzung) von jetzt bis Mitternacht
  `percent` % der Generatorleistung erreicht. Mit `band: max` zählt die Obergrenze der Prognose.
  Verglichen wird nur die Produktionsprognose, ohne Hausverbrauch und Akkuladung. Die Bedingung
  bedeutet also „Abregelung möglich“. Typisch ist ein Zeit-Trigger am Morgen, z. B. um den
  maximalen Ladestand der Hausbatterie vorübergehend zu senken.

```yaml
# Einschalten, sobald das Einspeiselimit erreicht ist
automation:
  - alias: "Entfeuchter an bei erreichtem Einspeiselimit"
    trigger:
      - trigger: solarmanager.generator_share_reached
        target:
          device_id: <device_id des Solar-Manager-Geräts>
        options:
          source: feed_in
          percent: 60
          for: "00:02:00"
    action:
      - action: switch.turn_on
        target:
          entity_id: switch.entfeuchter

  # Ausschalten, sobald die Produktion unter das Limit fällt (Prüfung alle 5 min)
  - alias: "Entfeuchter aus, wenn keine Abregelung mehr droht"
    trigger:
      - trigger: time_pattern
        minutes: "/5"
    condition:
      - condition: state
        entity_id: switch.entfeuchter
        state: "on"
      - condition: not
        conditions:
          - condition: solarmanager.is_power_above_generator_share
            target:
              device_id: <device_id des Solar-Manager-Geräts>
            options:
              source: production
              percent: 60
              for: "00:00:00"
    action:
      - action: switch.turn_off
        target:
          entity_id: switch.entfeuchter
```

### Automation: Wallbox auf «Nur Solar» bei PV-Überschuss (klassisch mit `numeric_state`)

```yaml
automation:
  alias: "Wallbox Solar-Modus bei PV-Überschuss"
  trigger:
    - platform: numeric_state
      entity_id: sensor.solar_manager_netzleistung_bezug_einspeisung
      below: -500        # > 500 W Einspeisung
      for: "00:02:00"
  action:
    - action: select.select_option
      target:
        entity_id: select.meine_wallbox_modus
      data:
        option: "Nur Solar"
```

### Automation: Benachrichtigung wenn Batterie voll und Export aktiv

```yaml
automation:
  alias: "Benachrichtigung: Batterie voll, PV-Überschuss"
  trigger:
    - platform: numeric_state
      entity_id: sensor.solar_manager_batterie_soc
      above: 95
  condition:
    - condition: numeric_state
      entity_id: sensor.solar_manager_netz_export
      above: 300
  action:
    - action: notify.mobile_app_mein_telefon
      data:
        title: "Solar Manager"
        message: "Batterie voll – {{ states('sensor.solar_manager_netz_export') }} W Überschuss ins Netz."
```
### Dashboard-Beispiel E-Auto und Batterie Lademodi
<img width="1372" height="851" alt="image" src="https://github.com/user-attachments/assets/f296c939-d4c1-4a22-a829-55fd932954f6" />

---

## Fehlerbehebung

### Alle Entities zeigen «Nicht verfügbar»

**Symptom:** Nach dem Start oder nach einer Weile sind alle Sensoren unavailable.  
**Lösung:** Protokoll auf `WARNING`/`ERROR` von `custom_components.solarmanager` prüfen. Häufigste Ursache: Cloud nicht erreichbar oder Zugangsdaten abgelaufen → unter Einstellungen → Geräte & Dienste → **Neu authentifizieren**.

### «Ungültige Anmeldedaten» / Reauth-Benachrichtigung

**Symptom:** HA zeigt automatisch eine Reauth-Aufforderung oder der API Key schlägt fehl.  
**Lösung:** Neuen API Key im Solar Manager Portal erstellen (Profil → Cloud-API-Schlüssel) und unter **Neu authentifizieren** eintragen. Wichtig: Token sofort kopieren, er ist nur einmal sichtbar.

### Ein Gerät taucht nicht als Entity auf

**Symptom:** Gerät ist im Solar Manager Portal sichtbar, aber keine HA-Entity vorhanden.  
**Lösung:** Neue Geräte werden automatisch erkannt, sobald sie im Datenstream bzw. in den Geräte-Metadaten auftauchen (spätestens nach ~60 Sekunden). Erscheint das Gerät dennoch nicht, die Integration neu laden (Einstellungen → Geräte & Dienste → Solar Manager → `⋮` → **Neu laden**) und prüfen, ob das Gerät im Portal korrekt dem Gateway zugeordnet ist.

### Zweites Gerät „Solar Manager“ ohne Entitäten

**Symptom:** Unter dem Integrationseintrag gibt es ein weiteres, leeres Gerät „Solar Manager“, typischerweise nach einem früheren Wechsel Cloud ↔ Lokal oder einer neuen Gateway-IP.
**Lösung:** Ab v1.14.3 räumt die Integration solche Geräte beim Update selbst auf. Bleibt trotzdem eines übrig, lässt es sich auf seiner Geräteseite über `⋮` → **Löschen** entfernen. Das aktive Gateway-Gerät ist davor geschützt.

### Werte aktualisieren sich zu selten

**Symptom:** Sensoren spiegeln den aktuellen Zustand nicht schnell genug wider.  
**Lösung:** Update-Intervall reduzieren: Einstellungen → Geräte & Dienste → Solar Manager → **Konfigurieren** → Scan-Intervall (Minimum empfohlen: 10 s, API-Rate-Limit beachten).

### API Key kann nicht erstellt werden (Bereich nicht sichtbar)

**Symptom:** Kein Menüpunkt «Cloud-API-Schlüssel» im Portal sichtbar.  
**Lösung:** Feature wird auf Anfrage freigeschaltet — Solar Manager Support kontaktieren.

---

## Deinstallation

1. Einstellungen → Geräte & Dienste → **Solar Manager** → `⋮` → **Löschen**
2. Home Assistant neu starten
3. Den Ordner `custom_components/solarmanager` aus `<config>/custom_components/` entfernen (bei manueller Installation) oder die Integration im Marketplace (vor Home Assistant 2026.11: in HACS) deinstallieren

---

## Issues & Beiträge

Fehler und Feature-Requests bitte im [Issue Tracker](https://github.com/Soardiac/ha-solarmanager/issues) melden.

---

## Hinweis zur KI-Verwendung

Ich habe diese Integration für mich geschrieben, weil keine der anderen passend für mich war. Die Arbeit ist besser investiert, wenn auch andere davon profitieren, darum ist das hier verfügbar und wird gepflegt. Ich verwende Claude Code (oder andere Tools) zur Unterstützung, anders ist es nicht zu machen. KI-Code ist von mir gechecked.
