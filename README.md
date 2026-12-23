# DODENA AKUDIKO

- ESPHome desktop firmware: **0.1.13**
- Home Assistant custom integration: **0.1.0**

Ein gemeinsames ESPHome-Paket, ein individuelles Geräteprofil pro Pod und eine lokale Home-Assistant-Integration zur zentralen Raumverwaltung.

## 1. Migration des Test-Pods zum Wohnzimmer

Voraussetzungen: ESPHome 2026.11.2 oder neuer, Home Assistant Core 2026.12 oder neuer für die Integration. Für das erste OTA muss der bisherige Test-Pod im WLAN erreichbar sein.

1. Sichere den bisherigen ESPHome-Ordner, insbesondere `akudiko.yaml`, `secrets.yaml`, sämtliche Assets und die bisherige Factory-Firmware.
2. Erstelle im vorhandenen ESPHome-Konfigurationsordner `akudiko/assets/`. Kopiere zuerst **den gesamten bisherigen Ordner `assets/`** dorthin. Wichtig sind auch die lokal vorhandenen Dateien `wake.wav`, `test-tone.wav`, `computer.json`, `computer_en.json` und alle von deren Manifests referenzierten TFLite-Dateien. Diese privat bereitgestellten Dateien befinden sich nicht im GitHub-Paket.
3. Kopiere anschließend den **Inhalt** von `esphome/` aus diesem Repository in deinen ESPHome-Konfigurationsordner. Die neue Struktur lautet:

   ```text
   esphome/
   ├── secrets.yaml                # unverändert vorhanden; nicht veröffentlichen
   ├── akudiko-wohnzimmer.yaml
   └── akudiko/
       ├── firmware.yaml
       ├── ble_anchor.yaml          # optional, nicht aktiviert
       └── assets/
   ```

4. Die bisherige `secrets.yaml` bleibt im ESPHome-Hauptordner. Das Wohnzimmer-Profil verwendet die bestehenden Secret-Namen `wifi_ssid`, `wifi_password`, `akudiko_api_key` und `akudiko_ota_password`. Keine neuen Schlüssel nötig. Falls du die bisherige YAML lokal angepasst hattest (Raumwerte oder Dateinamen), übertrage diese Einstellungen in die Substitutionen des neuen Geräteprofils.
5. Versuche die Installation des Profils `akudiko-wohnzimmer.yaml` über ESPHome **im Netzwerk**. Bei der ersten Installation ignoriert der Device Builder möglicherweise die bestehende OTA-Installation; wähle unter erweiterten Optionen die bekannte IP des Test-Pods, falls der eingetragene alte Hostname nicht aufgelöst wird. `wifi.use_address` zeigt absichtlich zunächst auf `akudiko-test-3934e4.local`. Überprüfe, dass es tatsächlich der Test-Pod ist.
6. Nach erfolgreicher Umbenennung auf `akudiko-wohnzimmer-3934e4.local` entferne `wifi.use_address` aus dem Profil (bzw. den leeren lokalen `wifi:`-Block). Weitere OTA-Updates verwenden dann den neuen Namen. Prüfe in Home Assistant die bestehende ESPHome-Geräteregistrierung und teile dem Gerät den Bereich Wohnzimmer zu. Falls die Verbindung nicht automatisch wieder hergestellt wird, konfiguriere den vorhandenen ESPHome-Eintrag mit der neuen IP/dem neuen Hostnamen neu. Alte Entitäts-IDs nicht pauschal löschen oder ändern.
7. Verschiebe die alte Test-YAML *nach erfolgreicher Migration* außerhalb des ESPHome-Konfigurationsordners. Noch nicht funktionierende Updates lassen sich mit der gesicherten Firmware über USB wiederherstellen.

Weitere Geräte erhalten je ein kleines YAML-Profil, einen eindeutigen Namen/Profilbezeichner und eigene API-/OTA-Secrets in derselben privaten secrets.yaml. Das gemeinsam genutzte Paket und die Assets müssen nicht kopiert werden. Bei einem neuen Gerät wird `use_address` nicht benötigt.

## 2. Integration installieren

Kopiere `custom_components/dodena_akudiko/` nach `/config/custom_components/dodena_akudiko/` in Home Assistant und starte Home Assistant neu. Füge anschließend unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** „DODENA AKUDIKO“ hinzu. Die ESPHome-Integration bleibt installiert.

Das Repository ist für die HACS-Verzeichnisstruktur vorbereitet. Für HACS-Veröffentlichung müssen die tatsächlichen GitHub-Adressen der Dokumentation und des Issue-Trackers sowie der Repository-Codeowner im Manifest ergänzt werden. Ohne diese Angaben manuell installieren.

## 3. Raumverwaltung

Öffne die Optionen der AKUDIKO-Integration:

1. **Raumfreigaben und Privatquartiere:** Alle Räume, die von AKUDIKO gesteuert werden dürfen, explizit als gemeinschaftlich oder privat klassifizieren. Alle übrigen Räume bleiben gesperrt. Markiere auch Privatquartiere, die noch keinen Pod haben.
2. **Einzelentitäten freigeben:** Wähle die tatsächlich gewünschten physischen Einzelgeräte, Sensoren und Thermostate aus (z. B. KAJPLATS-Lampen, Schalter und Heizkörperthermostate). Gruppen, indirekte Steuerung, Automationen und Administratoraktionen sind nicht Teil dieser API. Kontrolliere, dass ausgewählte Schalter keine raumübergreifenden Automationen auslösen.
3. **Pod hinzufügen oder bearbeiten:** Wähle den ESPHome-Pod AKUDIKO Wohnzimmer. Der gewählte Raum muss mit der Gerätezuordnung in Home Assistant übereinstimmen. Maximal ein Pod pro Raum. Optional Temperaturfühler und Thermostat angeben. Beide müssen für diesen Raum freigegeben sein. Die Ankerkoordinaten zunächst deaktiviert lassen, bis sie vermessen sind.
4. Übertrage die Raumquellen aus der Integration an den Pod: **Entwicklerwerkzeuge → Aktionen → DODENA AKUDIKO: Raumquellen auf Pod übertragen**. Wähle das Gerät und führe aus. Bei geänderten Feldern wird nach bestätigter Übertragung der Neustart angefordert. Die bisherigen Werte in den ESPHome-Geräteeinstellungen lassen sich weiterhin sehen. Änderungen dort allein aktualisieren die zentrale Freigabe nicht; bei abweichender Thermostatzuordnung verweigert die Integration die Touchsteuerung.

Der Touchscreen sendet ausschließlich ein natives ESPHome-Geräteereignis, keine direkte service/action-Anfrage an climate.set_temperature. Die Zuordnung wird vom Event-Entity im HA-Register abgeleitet. Ist die Integration nicht eingerichtet oder stimmt der konfigurierte Thermostat nicht überein, bleibt die Aktion gesperrt. Bei fehlender Bestätigung spielt die Firmware den vorhandenen Fehlerton. Der bisherige Sollwertbereich 5–30 °C und die Thermostatgrenzen gelten weiterhin.

## 4. Mistral / Sprachsteuerung: WICHTIG

Verwende einen eigenen AKUDIKO-Sprachassistenten bzw. eine dafür vorgesehene Assist-Pipeline. Aktiviere in der Mistral-Konversation unter den Home-Assistant-APIs **ausschließlich DODENA AKUDIKO – Raumsteuerung**. Deaktiviere „Device control“, „Home Assistant“, „ESPHome Device Builder“, Spook, Frigate und andere APIs mit Steuerzugriff. Deaktiviere die Option „Befehle bevorzugt lokal behandeln“ / „Prefer handling commands locally“, sofern sie angeboten wird. Weise diese Pipeline den AKUDIKO-Pods zu. Nicht die Standard-Assist-Pipeline als Steuerungs-Fallback verwenden.

Die AKUDIKO-API erhält die Geräte-ID vom Home-Assistant-Sprachkontext; das Modell kann keinen anderen Pod als Ursprung angeben. Die Integration erlaubt nur registrierte, eindeutig zugeordnete Pods, explizit freigegebene Einzelentitäten und direkte unterstützte Aktionen. Eigene private und gemeinsam genutzte Räume sind erlaubt; fremde Privatquartiere sind gesperrt. Erlaubte Funktionen: Zustand lesen, Licht/Schalter ein- und ausschalten, einzelnen aktiven Celsius-Sollwert einstellen. Bei verweigerten Tool-Aufrufen wird die vorhandene lokale Fehlerton-Funktion des anfragenden Pods direkt ausgelöst. Die Modellantwort soll genau `AKUDIKO_DENIED` sein, wenn eine Anfrage nicht ausgeführt werden kann. Allgemeine Wissensfragen können weiterhin vom Modell beantwortet werden.

**Berechtigungsgrenze:** Die Integration schützt den eigenen Steuerungsweg. Sie ersetzt nicht Home Assistants globale Zugriffskontrolle oder die Konfiguration anderer Assist-Pipelines und kann keine unabhängigen Aktionen/Automationen, direkten Dashboardzugriffe, fremde APIs oder absichtlich missbräuchlich programmierte Geräte überwachen. Die Registrierung und Freigabe darf nur von Admins gepflegt werden; ESPHome-Keys privat halten. Für die Pods muss die exklusive API/Pipeline eingerichtet sein, bevor die Privatquartier-Sperre beansprucht wird. Die Rückmeldung hängt von der korrekten Übermittlung des Sprachkontexts durch den verwendeten Conversation Agent ab. Bei fehlender Geräte-ID wird der Steuerungszugriff verweigert. Eine zugewiesene private Kammer ohne Pod bleibt für alle anderen Pods gesperrt.

## 5. Trilateration: Vorbereitung

Die Integration speichert pro Pod optional X/Y/Z-Meterkoordinaten in einem gemeinsamen lokalen Koordinatensystem und eine RSSI-Kalibrierkorrektur dB. Z repräsentiert die Höhe und kann daher mehrere Stockwerke abbilden. Noch keine Positionsberechnung, keine automatische Personenverfolgung.

Das optionale Paket `akudiko/ble_anchor.yaml` wird standardmäßig nicht aufgebaut. Später, nach einem Hardwaretest, kann es in einem einzelnen Geräteprofil aktiviert werden:

```yaml
substitutions:
  # zusätzlich zu den bisherigen Profilsubstitutionen:
  akudiko_beacon_mac: !secret akudiko_beacon_mac
  akudiko_beacon_label: akudiko-beacon-1

packages:
  firmware: !include akudiko/firmware.yaml
  ble_anchor: !include akudiko/ble_anchor.yaml
```

Lege den MAC-Secret-Eintrag in der privaten secrets.yaml an. Nutze nur einen ausdrücklich vereinbarten Beacon, dieselbe Beacon-ID und MAC für alle Anker einer Messgruppe. Der Messschalter („AKUDIKO Anker Messung“) startet ausgeschaltet und muss bewusst eingeschaltet werden. Passive dreisekündige Scanfenster laufen nur in größeren Abständen, bei verbundenem HA und in bekannten Audio-Ruhephasen; laufende Scans werden bei Assist-/Audio-Aktivität abgebrochen. Es gibt keine allgemeine Bluetooth-Proxy-Funktion oder MAC-Liste. RSSI, Empfangszeit, Beacon-ID und Ankerkoordinaten können in der Integration zusammengeführt werden; nur der letzte Messwert pro Anker ist im Arbeitsspeicher verfügbar. HA kann die RSSI-Diagnoseentität über Recorder separat historisieren; bei Bedarf vom Recorder ausschließen. BLE-Koexistenz, Speicherbedarf und Messgenauigkeit müssen auf dem ersten Pod vor der Aktivierung weiterer Anker erprobt werden.


## Development preview 0.1.14 / 0.1.1
See RELEASE_NOTES.md for configuration and limitations. Merge changed files into the existing installation; retain the device profile and secrets. Automatic domain approvals are opt-in and explicit blocks take precedence. Review indirect effects of physical devices before enabling a domain.
