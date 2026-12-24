# DODENA AKUDIKO

- ESPHome desktop firmware: **0.1.20**
- Home Assistant custom integration: **0.1.5**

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
       ├── ble_anchor.yaml          # BLE-Messung, von firmware.yaml geladen
       ├── location.yaml            # Ortungsansicht, von firmware.yaml geladen
       ├── weather.yaml             # Wetteransicht, von firmware.yaml geladen
       └── assets/
   ```

4. Die bisherige `secrets.yaml` bleibt im ESPHome-Hauptordner. Das Wohnzimmer-Profil verwendet die bestehenden Secret-Namen `wifi_ssid`, `wifi_password`, `akudiko_api_key` und `akudiko_ota_password`. Keine neuen Schlüssel nötig. Falls du die bisherige YAML lokal angepasst hattest (Raumwerte oder Dateinamen), übertrage diese Einstellungen in die Substitutionen des neuen Geräteprofils.
5. Versuche die Installation des Profils `akudiko-wohnzimmer.yaml` über ESPHome **im Netzwerk**. Bei der ersten Installation ignoriert der Device Builder möglicherweise die bestehende OTA-Installation; wähle unter erweiterten Optionen die bekannte IP des Test-Pods, falls der eingetragene alte Hostname nicht aufgelöst wird. `wifi.use_address` zeigt absichtlich zunächst auf `akudiko-test-<mac-suffix>.local`. Überprüfe, dass es tatsächlich der Test-Pod ist.
6. Nach erfolgreicher Umbenennung auf `akudiko-wohnzimmer-<mac-suffix>.local` entferne `wifi.use_address` aus dem Profil (bzw. den leeren lokalen `wifi:`-Block). Weitere OTA-Updates verwenden dann den neuen Namen. Prüfe in Home Assistant die bestehende ESPHome-Geräteregistrierung und teile dem Gerät den Bereich Wohnzimmer zu. Falls die Verbindung nicht automatisch wieder hergestellt wird, konfiguriere den vorhandenen ESPHome-Eintrag mit der neuen IP/dem neuen Hostnamen neu. Alte Entitäts-IDs nicht pauschal löschen oder ändern.
7. Verschiebe die alte Test-YAML *nach erfolgreicher Migration* außerhalb des ESPHome-Konfigurationsordners. Noch nicht funktionierende Updates lassen sich mit der gesicherten Firmware über USB wiederherstellen.

Weitere Geräte erhalten je ein kleines YAML-Profil, einen eindeutigen Namen/Profilbezeichner und eigene API-/OTA-Secrets in derselben privaten secrets.yaml. Das gemeinsam genutzte Paket und die Assets müssen nicht kopiert werden. Bei einem neuen Gerät wird `use_address` nicht benötigt.

## 2. Integration installieren

Kopiere `custom_components/dodena_akudiko/` nach `/config/custom_components/dodena_akudiko/` in Home Assistant und starte Home Assistant neu. Füge anschließend unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** „DODENA AKUDIKO“ hinzu. Die ESPHome-Integration bleibt installiert.

Das Repository ist für die HACS-Verzeichnisstruktur vorbereitet. Für HACS-Veröffentlichung müssen die tatsächlichen GitHub-Adressen der Dokumentation und des Issue-Trackers sowie der Repository-Codeowner im Manifest ergänzt werden. Ohne diese Angaben manuell installieren.

## 3. Raumverwaltung

Öffne die Optionen der AKUDIKO-Integration:

1. **Raumfreigaben und Privatquartiere:** Alle Räume, die von AKUDIKO gesteuert werden dürfen, explizit als gemeinschaftlich oder privat klassifizieren. Alle übrigen Räume bleiben gesperrt. Markiere auch Privatquartiere, die noch keinen Pod haben.
2. **Entitäten freigeben:** Optional können die gewünschten direkten Gerätedomänen automatisch freigegeben werden. Einzelne Entitäten lassen sich zusätzlich freigeben oder explizit sperren; Sperren haben immer Vorrang. Möglich sind Lampen, Schalter, Thermostate, Sensoren, Auswahllisten (Dropdowns) und Zahlenwerte. Entitäten ohne Gerät, z. B. Helfer, Template-Entitäten und virtuelle Thermostate, sind ebenfalls möglich, siehe unten. Gruppen, Skripte, Szenen, Automationen, Konfigurationsentitäten und Administratoraktionen sind nicht Teil dieser API. Kontrolliere, dass ausgewählte Schalter keine raumübergreifenden Automationen auslösen.
3. **Pod hinzufügen oder bearbeiten:** Wähle den ESPHome-Pod AKUDIKO Wohnzimmer. Der gewählte Raum muss mit der Gerätezuordnung in Home Assistant übereinstimmen. Maximal ein Pod pro Raum. Optional Temperaturfühler und Thermostat angeben. Beide müssen diesem Raum zugeordnet und freigegeben sein; der Dialog nennt am jeweiligen Feld, was fehlt. Die Ankerkoordinaten zunächst deaktiviert lassen, bis sie vermessen sind.
4. Übertrage die Raumquellen aus der Integration an den Pod: **Entwicklerwerkzeuge → Aktionen → DODENA AKUDIKO: Raumquellen auf Pod übertragen**. Wähle das Gerät und führe aus. Bei geänderten Feldern wird nach bestätigter Übertragung der Neustart angefordert. Die bisherigen Werte in den ESPHome-Geräteeinstellungen lassen sich weiterhin sehen. Änderungen dort allein aktualisieren die zentrale Freigabe nicht; bei abweichender Thermostatzuordnung verweigert die Integration die Touchsteuerung.

### Entitäten ohne Gerät

1. Die Entität braucht eine eindeutige ID. Über die Oberfläche angelegte Helfer haben sie immer, in YAML angelegte Entitäten nur mit `unique_id`.
2. In den Einstellungen der Entität den **Bereich** wählen. Ohne Gerät ist das die einzige Raumangabe.
3. In AKUDIKO unter „Entitäten freigeben“ **einzeln** auswählen. Die automatische Freigabe eines Gerätetyps genügt bei Helfern bewusst nicht.

Template-Schalter und in andere Typen umgewandelte Schalter können beliebige Aktionen auslösen, auch in anderen Räumen. Nur freigeben, wenn ihre Wirkung bekannt ist.

Der Touchscreen sendet ausschließlich ein natives ESPHome-Geräteereignis, keine direkte service/action-Anfrage an climate.set_temperature. Die Zuordnung wird vom Event-Entity im HA-Register abgeleitet. Ist die Integration nicht eingerichtet oder stimmt der konfigurierte Thermostat nicht überein, bleibt die Aktion gesperrt. Bei fehlender Bestätigung spielt die Firmware den vorhandenen Fehlerton. Der bisherige Sollwertbereich 5–30 °C und die Thermostatgrenzen gelten weiterhin.

## 4. Mistral / Sprachsteuerung: WICHTIG

Verwende einen eigenen AKUDIKO-Sprachassistenten bzw. eine dafür vorgesehene Assist-Pipeline. Aktiviere in der Mistral-Konversation unter den Home-Assistant-APIs **ausschließlich DODENA AKUDIKO – Raumsteuerung**. Deaktiviere „Device control“, „Home Assistant“, „ESPHome Device Builder“, Spook, Frigate und andere APIs mit Steuerzugriff. Deaktiviere die Option „Befehle bevorzugt lokal behandeln“ / „Prefer handling commands locally“, sofern sie angeboten wird. Weise diese Pipeline den AKUDIKO-Pods zu. Nicht die Standard-Assist-Pipeline als Steuerungs-Fallback verwenden.

Die AKUDIKO-API erhält die Geräte-ID vom Home-Assistant-Sprachkontext; das Modell kann keinen anderen Pod als Ursprung angeben. Die Integration erlaubt nur registrierte, eindeutig zugeordnete Pods, explizit freigegebene Einzelentitäten und direkte unterstützte Aktionen. Eigene private und gemeinsam genutzte Räume sind erlaubt; fremde Privatquartiere sind standardmäßig gesperrt. Eine administrativ erteilte, zeitlich begrenzte Autorisierung kann ausschließlich einzelne explizit freigegebene Entitäten eines fremden Privatbereichs freischalten. Erlaubte Funktionen: Zustand lesen, Licht/Schalter ein- und ausschalten, einzelnen aktiven Celsius-Sollwert einstellen, Option einer Auswahlliste wählen, Zahlenwert innerhalb seiner Grenzen setzen, Ansicht auf dem anfragenden Pod öffnen. Bei verweigerten Tool-Aufrufen wird die vorhandene lokale Fehlerton-Funktion des anfragenden Pods direkt ausgelöst. Die Modellantwort soll genau `AKUDIKO_DENIED` sein, wenn eine Anfrage nicht ausgeführt werden kann. Allgemeine Wissensfragen können weiterhin vom Modell beantwortet werden.

### Ansichten per Sprache öffnen

„Computer, zeige mir die Ortung“ oder „zeige mir die Temperatur“ öffnet die passende Ansicht auf dem Pod, der gefragt wurde. Möglich sind Uhr, Raumklima, Mikrofontest, Wecker, Anker, Ortung, Wetter und Über. Die Ansicht erscheint nach der Sprachantwort. Zusätzliche Sätze oder Automationen sind nicht nötig, solange die Pipeline die AKUDIKO-API verwendet.

Dieselbe Auswahl steht als Entität „AKUDIKO Bildschirm“ am Pod bereit, z. B. für eigene Automationen.

**Berechtigungsgrenze:** Die Integration schützt den eigenen Steuerungsweg. Sie ersetzt nicht Home Assistants globale Zugriffskontrolle oder die Konfiguration anderer Assist-Pipelines und kann keine unabhängigen Aktionen/Automationen, direkten Dashboardzugriffe, fremde APIs oder absichtlich missbräuchlich programmierte Geräte überwachen. Die Registrierung und Freigabe darf nur von Admins gepflegt werden; ESPHome-Keys privat halten. Für die Pods muss die exklusive API/Pipeline eingerichtet sein, bevor die Privatquartier-Sperre beansprucht wird. Die Rückmeldung hängt von der korrekten Übermittlung des Sprachkontexts durch den verwendeten Conversation Agent ab. Bei fehlender Geräte-ID wird der Steuerungszugriff verweigert. Eine zugewiesene private Kammer ohne Pod bleibt für alle anderen Pods gesperrt.

## 5. Update auf 0.1.20 / 0.1.5

Dieses ZIP ist ein **Quellcode-Update**, kein Factory-Image und keine neue vollständige Installation. Den Inhalt von `esphome/` und `custom_components/` in die entsprechenden bestehenden Verzeichnisse kopieren (zusammenführen, nicht den gesamten Ordner ersetzen). Lokale Profile, Zugangsdaten, Wake-Word-Modelle und private Tondateien beibehalten. Die YAML im Device Builder zuerst validieren, dann kompilieren und zunächst nur den Wohnzimmer-Pod per OTA aktualisieren. Den bisherigen Firmwarestand und eine HA-Sicherung für die Rückkehr aufbewahren. Integration nach dem Kopieren der Dateien durch HA-Neustart laden.

Dieses Update setzt 0.1.19 / 0.1.4 voraus. Firmware und Integration gemeinsam aktualisieren und den Ordner `custom_components/dodena_akudiko/` einschließlich `translations/` kopieren. Danach die Wetterquelle wählen (Abschnitt 10) und bei Bedarf den Gerätetracker je Beacon aktivieren (Abschnitt 9). Falls das Geräteprofil eine Zeile `ble_anchor: !include akudiko/ble_anchor.yaml` oder die Werte `akudiko_beacon_mac` und `akudiko_beacon_label` enthält, diese entfernen. Die nicht mehr verwendeten Entitäten „AKUDIKO Anker RSSI“ und „AKUDIKO Anker Beacon-ID“ lassen sich danach in Home Assistant löschen. Beim Kompilieren wird die Schrift Antonio einmalig von Google Fonts geladen; alternativ in der Substitution `display_font` eine lokale TTF-Datei angeben.

Für die Sprachsteuerung bleiben die exklusive AKUDIKO-API und die zuvor konfigurierte Assist-Pipeline erforderlich. Ein eigenes Wake-Word-Modell „AKUDIKO“ muss separat trainiert und bereitgestellt werden; die vorhandenen deutschen und englischen Computer-Modelle werden weiterhin verwendet.

## 6. Display und Bedienung

Horizontal wischen wechselt zyklisch durch acht Ansichten. Die Anzeige verwendet zwei Rahmen: den Winkel mit farbigem Band oben, links und unten sowie den Doppelwinkel mit zwei Feldern für das Raumklima. Touchflächen verwenden dieselbe Geometrie wie die Darstellung.

| Ansicht | Anzeige und Bedienung |
|---|---|
| Uhr | Zeit, Datum, Wochentag, Profilname, nächster Wecker, Sekundenbalken; tippen für Assist |
| Raumklima | Isttemperatur und Sollwert; Minus/Plus bei freigegebenem Thermostat |
| Mikrofontest | Feld unten rechts startet die lokale fünfsekündige Aufnahme bzw. bricht ab; Peak, RMS, Clipping und Verstärkung |
| Wecker | Titel oben wechselt den Wecker; POD/BLE wählt den Modus; TAGE wechselt das Tagesmuster; −5/+5 stellt die Zeit; Feld unten rechts schaltet AN/AUS |
| Anker | Kalibrierstatus, Distanz oder RSSI, Alter der Messung, stärkster Beacon, Anzahl registrierter Beacons, Scanstatus |
| Ortung | Drehender 3D-Würfel oder Deckliste, Karte und Zoom; siehe unten |
| Wetter | Aktuelles Wetter, die nächsten fünf Stunden und der nächste Tag |
| Über | Firmwareversion und ESPHome-Version |

Das linke blaue Feld zeigt die Verbindung. Es wird rot und nennt WLAN oder HA, wenn diese Verbindung fehlt.

Ereignisansichten: Startanimation, Sprachdialog, Autorisierung, roter und gelber Alarm, klingelnder Wecker, abgelehnte Anfrage (Hinweis und vorhandener Fehlerton), Verbindung/System. Hausalarm hat Vorrang vor Wecker und Sprachdialog. Die Startanimation läuft bis zur Verbindung und einem vollständigen Durchlauf, jedoch mit einem Offline-Timeout. Die Verbindungsansicht erscheint kurz bei API-Verbindungsänderungen.

### Ortung

| Feld | Funktion |
|---|---|
| ZIEL 1/3 (unten links) oder Titel oben | Nächster freigegebener Beacon |
| Hoch / runter wischen | In Deckliste und Karte ein Deck höher oder tiefer |
| LISTE / 3D (links) | Wechsel zwischen Würfel und Deckliste; die Auswahl bleibt gespeichert |
| KARTE (unten rechts) | Grundriss des aktuellen Decks; dort öffnet Tippen auf den Grundriss den Zoom |
| ZURÜCK / KARTE (unten rechts) | Eine Ebene zurück |

Ist der Beacon einer Person zugeordnet, steht deren Name statt der Beacon-ID an der vermuteten Position. Ein gewähltes Deck bleibt stehen, bis erneut gewischt, der Beacon gewechselt oder die Ansicht verlassen wird. Unten steht dann, auf welchem Deck sich das Ziel befindet.

Das blaue Feld links zeigt, wie viele Anker den Beacon empfangen, z. B. 4/6. Gefüllte Sterne sind empfangende Anker, leere empfangen den Beacon gerade nicht. Ein Ziel mit weißem Punkt ist eine gemessene Position, ein leerer Ring nur eine Näherung. Nach zwei Minuten ohne Berührung kehrt die Anzeige zur Uhr zurück. Die Einrichtung beschreibt Abschnitt 9.

### Lautstärke der Signaltöne

Jeder Ton hat in den Geräteeinstellungen einen eigenen Regler. Halber Wert klingt etwa halb so laut.

| Regler | Bereich | Vorgabe |
|---|---|---|
| Sprachbereitschaft Lautstaerke | 0–100 % | 20 % |
| Fehlerton Lautstaerke | 0–100 % | 25 % |
| Testton Lautstaerke | 0–100 % | 50 % |
| Wecker Lautstaerke | 30–100 % | 80 % |
| Alarm Gelb Lautstaerke | 30–100 % | 100 % |
| Alarm Rot Lautstaerke | 50–100 % | 100 % |

Bei 0 % ist der Ton aus. Die Lautstärke des Lautsprechers in Home Assistant gilt für Medien, Durchsagen und Sprachantworten. Eine Stummschaltung unterdrückt Bereitschafts- und Fehlerton, nicht aber Wecker und Hausalarm.

### Aktivierungswort

„Computer Modellsprache“ muss zur Aussprache passen:

| Auswahl | Erkennt |
|---|---|
| Deutsch | Deutsche Aussprache |
| Englisch (US) | Englische Aussprache |
| Deutsch + Englisch | Beide Aussprachen, mit etwas höherem Risiko für Fehlauslösungen |

Die „Mikrofon Pegelautomatik“ hält die Verstärkung zwischen 36 und 54 dB. Ein einzelnes lautes Geräusch verändert sie nicht. Bei wiederholter Übersteuerung sinkt sie um 6 dB und kehrt in ruhigen Phasen auf mindestens 48 dB zurück. Laufende Gespräche oder Fernsehton im Hintergrund verschlechtern die Erkennung deutlich; den Pod möglichst nicht neben Lautsprecher stellen. Die Empfindlichkeit lässt sich mit „Computer Erkennungsschwelle“ anpassen: niedriger bei ausbleibender Erkennung, höher bei Fehlauslösungen.

## 7. Wecker

Drei lokale Zeitpläne pro Pod sind in den Geräteeinstellungen und auf dem Weckerbildschirm verfügbar. Zeitwert ist die Minute des Tages (390 = 06:30). Tagesmaske: Montag = 1, Dienstag = 2, Mittwoch = 4, Donnerstag = 8, Freitag = 16, Samstag = 32, Sonntag = 64. 0 bedeutet einmalig, 31 Mo–Fr, 96 Wochenende, 127 täglich. Die Touch-Auswahl schaltet zwischen diesen vier Mustern; individuelle Kombinationen sind unter den HA-Entitäten einstellbar. Nach einmaligem Auslösen wird der betreffende Plan deaktiviert.

Der Alarm beginnt mit einem Viertel der eingestellten „Wecker Lautstaerke“ und erreicht nach 90 Sekunden den vollen Wert; STOP beendet ihn und „5 min“ aktiviert Schlummern. Nach fünf Minuten ununterbrochenem Klingeln endet er automatisch. Er klingelt auch bei stummgeschaltetem oder leise gestelltem Lautsprecher; danach gelten dessen Einstellungen wieder.

Jeder Plan kann Pod oder Beacon verwenden. Bei Beacon-Modus muss die Entität „AKUDIKO Wecker Beacon-ID“ den passenden zentral registrierten Beacon enthalten. Wenn die Integration keine ausreichend plausible frische Position erhält, der nächste Pod nicht ausdrücklich erlaubt oder nicht erreichbar ist oder keine Startbestätigung kommt, klingelt nach etwa fünf Sekunden der ursprüngliche Pod. Bei unklarer Netzwerklage können beide Pods klingeln; es ist keine garantierte akustische Empfangsbestätigung. Keine Router- oder Internetausfälle können durch einen Beacon behoben werden. Ohne gültige Uhrzeit (insbesondere nach Stromverlust ohne HA-Zeitsynchronisation) kann ein lokaler Wecker nicht zuverlässig auslösen.

## 8. Privatquartiere, temporäre Autorisierung

Die ursprüngliche Raumgrenze bleibt wirksam. In HA **Entwicklerwerkzeuge → Aktionen** stehen drei Admin-Aktionen zur Verfügung:

- `dodena_akudiko.issue_authorization`: Ursprungspod, fremden Privatbereich und Dauer (1–15 Minuten) wählen. Die Antwort enthält sechs zufällig erzeugte Buchstabierwörter/Ziffern (zum Beispiel „ALPHA BRAVO FOXTROTT 8 9 CHARLIE“). Der Einmalcode gilt 120 Sekunden.
- `dodena_akudiko.redeem_authorization`: denselben Pod, Bereich und Code im lokalen, authentifizierten Administratordialog eingeben. Nur einzeln freigegebene Entitäten werden freigeschaltet; Sperren, Gruppenverbot, lokale Touchsteuerung und zulässige Gerätetypen bleiben wirksam.
- `dodena_akudiko.revoke_authorization`: Freigabe und offenen Code sofort für Pod/Bereich widerrufen.

Nach fünf Fehlversuchen pro Pod innerhalb von zwei Minuten wird die Eingabe gesperrt. Codes werden innerhalb der Integration nur als HMAC gespeichert. Aus Sicherheitsgründen keine Aufnahme oder Weitergabe an Mistral / Cloud-STT: Die Code-Eingabe per Sprache bleibt deaktiviert, bis ein vertrauenswürdiger lokaler Verifikationsweg eingerichtet ist. HA-eigene Aufrufprotokolle/Traces können Aktionsdaten enthalten; nur den Admin-Dialog verwenden und Codes nicht unnötig historisieren. Neustart oder Optionsänderung löscht offene Codes und Freigaben.

## 9. Beacon, Ortung und Raspberry Pi als weiterer Anker

Beacons werden ausschließlich in der Integration angelegt. In ESPHome ist keine Einstellung nötig: Die Integration überträgt die Registrierungen an alle Pods, auch nach einem Pod-Neustart. Die Pods messen dann automatisch.

1. **Beacon registrieren:** In den Integrationsoptionen „Beacon registrieren / widerrufen“ eine Beacon-ID (Kleinbuchstaben, Zahlen, Bindestrich/Unterstrich), zuständigen Pod, erlaubte Alarm-Zielpods und ausdrückliche Einwilligung angeben. „Neuen Beacon mit MAC registrieren“ eignet sich für Sender mit fester BLE-MAC. „Neuen iBeacon registrieren“ verwendet stattdessen UUID, Major und Minor und funktioniert auch bei wechselnder MAC, z. B. mit dem BLE-Sender der Home-Assistant-App für Android. Bis zu zehn Beacons sind möglich. Zum Bearbeiten den vorhandenen Beacon auswählen; ohne Einwilligung wird er entfernt.
2. **Anker vermessen:** Unter „Pod hinzufügen oder bearbeiten“ für jeden Pod X/Y/Z in Metern eintragen und „Anker vermessen“ aktivieren.
3. **Beacon kalibrieren:** Beacon mit freier Sicht 1 m vor einen Pod legen, mindestens eine Minute warten und „Beacon in 1 m Abstand kalibrieren“ ausführen. Der gemessene Pegel wird als Referenz übernommen. Referenz und Pfadverlustexponent lassen sich im Beacon-Dialog auch von Hand eintragen.

Ein Beacon wird nur empfangen, solange er sendet. Viele Uhren und Kopfhörer senden nicht, während sie mit dem Handy verbunden sind; die Anker-Ansicht zeigt dann „KEIN EMPFANG“.

Die Anker-Ansicht und die Entität „AKUDIKO Anker Status“ nennen den jeweils nächsten fehlenden Schritt:

| Status | Bedeutung |
|---|---|
| Kein Beacon | Kein Beacon mit Einwilligung registriert |
| Nicht vermessen | Für diesen Pod fehlen die Koordinaten |
| Beacon offen | Beacon noch nicht kalibriert |
| Kalibriert | Anker vermessen und Beacon kalibriert, unabhängig vom aktuellen Empfang |

Jeder Pod misst alle 30 Sekunden für fünf Sekunden, bei geöffneter Ortungsansicht alle 10 Sekunden. Bei Sprach-, Mikrofontest- oder Alarmaktivität wird die Messung unterbrochen; der Schalter „AKUDIKO Anker Messung“ schaltet sie ganz ab. Nicht registrierte BLE-Geräte werden weder gespeichert noch gemeldet. Nur aktuelle Messwerte werden zentral verarbeitet; die HA-Recorder-Konfiguration kann die Entitäten „AKUDIKO Anker Messwerte“ und „AKUDIKO Beacon Liste“ historisieren, bei Bedarf ausschließen.

Für den **Raspberry Pi mit HAOS**: In HA Bluetooth aktivieren, dann in AKUDIKO „Raspberry Pi Anker“ den lokalen Adapter anhand seiner Bluetooth-Quelle auswählen, Bereich und gemessene X/Y/Z-Koordinaten eintragen. Das verwendet HA's per-Quell-Advertisement-API, keine zusätzliche ESPHome-Firmware auf dem Pi. Der Pi kann mehrere registrierte Beacon-Adressen sehen. Falls Adapter oder Quelle nicht verfügbar sind, gibt es keine Pi-Messwerte. Alle Anker benötigen Koordinaten im selben Bezugsrahmen in Metern.

Distanzanzeige nur bei kalibriertem Beacon; RSSI-Distanz ist eine Näherung. Für einen Beacon-Wecker werden mindestens vier räumlich nicht koplanare Anker, ausreichend frische zeitlich zusammenhängende Messwerte und eine widerspruchsarme Lösung gefordert. Bei mehrdeutiger Zuordnung oder einem nicht erlaubten nächstgelegenen Pod wird lokal geweckt. Keine Positionierungshistorie, keine Personenerkennung ohne Einwilligung.

### Ortungsansicht einrichten

1. **Pod:** Unter „Pod hinzufügen oder bearbeiten“ das Deck (-1 = KG bis 3 = DG) wählen und „Ortungsansicht auf diesem Pod freigeben“ aktivieren. Ohne Freigabe zeigt der Pod keine Orte, seine Messwerte werden aber verwendet.
2. **Beacon:** Im Beacon-Dialog „Ort dieses Beacons auf freigegebenen Pods anzeigen“ aktivieren.
3. **Räume:** Unter „Räume für die Ortungskarte“ je Raum Deck, Ecke mit den kleinsten X-/Y-Werten, Breite, Tiefe und ein Kürzel eintragen. Alle Decks verwenden denselben Nullpunkt wie die Ankerkoordinaten. Zum Entfernen den Raum auswählen und „Raum von der Karte entfernen“ aktivieren.
4. **Raspberry Pi:** Im Dialog des Pi-Ankers ebenfalls das Deck wählen.

| Vorhandene Anker | Anzeige |
|---|---|
| Ein Anker mit Deck | Deck; Raum des Ankers bei höchstens 4 m Entfernung |
| Zwei Anker mit Koordinaten auf dem Deck | Zusätzlich angenäherter Ort (Ring) |
| Drei oder mehr Anker mit Koordinaten auf dem Deck, nicht auf einer Linie, und kalibrierter Beacon | Gemessene Position mit geschätzter Abweichung |

Das Deck ist das des Ankers mit dem stärksten Empfang. Wände, Decken und Körper dämpfen das Signal; Abweichungen von mehreren Metern oder ein falsches Deck sind möglich. Die Ansicht eignet sich nicht für Sicherheits- oder Aufsichtszwecke. Der Beacon-Wecker verwendet weiterhin seine strengere eigene Berechnung.

Home Assistant sendet Orte nur an Pods mit geöffneter Ortungsansicht. Diese Übertragung wird nicht im Verlauf gespeichert; der Pod verwirft sie beim Schließen der Ansicht. Räume werden nur gespeichert, wenn für den Beacon ein Gerätetracker aktiviert ist.

### Beacon einer Person zuordnen

1. Im Beacon-Dialog „Gerätetracker mit dem Raum als Aufenthaltsort bereitstellen“ aktivieren. Es entsteht die Entität `device_tracker.beacon_<Beacon-ID>`.
2. In Home Assistant unter **Einstellungen → Personen** die Person öffnen und diesen Gerätetracker hinzufügen.

| Zustand | Bedeutung |
|---|---|
| Name des Raums | Raum ist bekannt |
| Zuhause | Beacon wird empfangen, Raum ist unbekannt |
| Abwesend | Seit drei Minuten kein Empfang |

Die Person übernimmt den Raum als Zustand und zählt weiterhin zur Zone „Zuhause“, auch wenn zusätzlich das Handy zugeordnet ist. Ohne Empfang des Beacons gilt wieder das Handy. Ein neuer Raum wird erst übernommen, wenn er sich 30 Sekunden lang bestätigt.

**Bestehende Automationen prüfen:** Wer den Zustand der Person mit „home“ vergleicht, erhält jetzt z. B. „Küche“. Stattdessen die Zone „Zuhause“ abfragen. Für andere Personen den Gerätetracker nur mit deren Einverständnis aktivieren, da Home Assistant den Raumverlauf speichert.

## 10. Wetter

In den AKUDIKO-Optionen „Wetterquelle für die Pods“ eine Wetter-Entität wählen, z. B. die der Integration Open-Meteo. Sie muss eine stündliche und eine tägliche Vorhersage liefern. Die Integration überträgt die Daten an alle Pods; die Pods selbst rufen nichts aus dem Internet ab.

## 11. Hausalarm und Flurlicht

In AKUDIKO-Optionen „Hausalarm und Flurlicht“ die vorhandenen HA-Rauchmelder (binary_sensor mit device_class smoke) und die Flur-Lichtbänder (light) auswählen. Rauch löst auf allen korrekt registrierten und erreichbaren Pods Rot aus. Das Flurlicht wird mit 100 % Helligkeit eingeschaltet. Als gelben Alarm oder zum manuellen Rücksetzen die Admin-Aktion `dodena_akudiko.set_alert` mit Gelb bzw. Normal verwenden. Solange ein konfigurierter Melder „on“ ist, bleibt Rot gesperrt gegen Herabstufung. Beim Rücksetzen bleibt Flurlicht absichtlich an; separat ausschalten. Pods, die sich wieder verbinden, übernehmen den aktiven Alarm.

Die mitgelieferten roten und gelben Töne sind eigene Signale. Eigene vorhandene Audiodateien können über Profilsubstitutionen `red_alert_sound` und `yellow_alert_sound` (WAV, 16 kHz, Mono, 16 Bit) konfiguriert werden. Originale Serien-Tondateien sind nicht Bestandteil des Pakets. Der Hausalarm ist eine zusätzliche Anzeige/Tonausgabe, kein Ersatz für eigenständig funktionierende geprüfte Rauchwarnmelder oder eine verlässliche Notbeleuchtung. Bei Strom-, WLAN-, HA- oder Hardwareausfall ist die Zusatzfunktion nicht garantiert.
