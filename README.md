# DODENA AKUDIKO

- ESPHome desktop firmware: **0.1.28**
- Home Assistant custom integration: **0.1.14**

Ein gemeinsames ESPHome-Paket, ein individuelles Geräteprofil pro AKUDIKO und eine lokale Home-Assistant-Integration zur zentralen Raumverwaltung.

## 1. Migration des Test-AKUDIKOs zum Wohnzimmer

Voraussetzungen: ESPHome 2026.11.2 oder neuer, Home Assistant Core 2026.12 oder neuer für die Integration. Für das erste OTA muss der bisherige Test-AKUDIKO im WLAN erreichbar sein.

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
       ├── greeting.yaml            # Begrüßung nach dem Start, von firmware.yaml geladen
       └── assets/
   ```

4. Die bisherige `secrets.yaml` bleibt im ESPHome-Hauptordner. Das Wohnzimmer-Profil verwendet die bestehenden Secret-Namen `wifi_ssid`, `wifi_password`, `akudiko_api_key` und `akudiko_ota_password`. Keine neuen Schlüssel nötig. Falls du die bisherige YAML lokal angepasst hattest (Raumwerte oder Dateinamen), übertrage diese Einstellungen in die Substitutionen des neuen Geräteprofils.
5. Versuche die Installation des Profils `akudiko-wohnzimmer.yaml` über ESPHome **im Netzwerk**. Bei der ersten Installation ignoriert der Device Builder möglicherweise die bestehende OTA-Installation; wähle unter erweiterten Optionen die bekannte IP des Test-AKUDIKOs, falls der eingetragene alte Hostname nicht aufgelöst wird. `wifi.use_address` zeigt absichtlich zunächst auf `akudiko-test-<mac-suffix>.local`. Überprüfe, dass es tatsächlich der Test-AKUDIKO ist.
6. Nach erfolgreicher Umbenennung auf `akudiko-wohnzimmer-<mac-suffix>.local` entferne `wifi.use_address` aus dem Profil (bzw. den leeren lokalen `wifi:`-Block). Weitere OTA-Updates verwenden dann den neuen Namen. Prüfe in Home Assistant die bestehende ESPHome-Geräteregistrierung und teile dem Gerät den Bereich Wohnzimmer zu. Falls die Verbindung nicht automatisch wieder hergestellt wird, konfiguriere den vorhandenen ESPHome-Eintrag mit der neuen IP/dem neuen Hostnamen neu. Alte Entitäts-IDs nicht pauschal löschen oder ändern.
7. Verschiebe die alte Test-YAML *nach erfolgreicher Migration* außerhalb des ESPHome-Konfigurationsordners. Noch nicht funktionierende Updates lassen sich mit der gesicherten Firmware über USB wiederherstellen.

Weitere Geräte erhalten je ein kleines YAML-Profil, einen eindeutigen Namen/Profilbezeichner und eigene API-/OTA-Secrets in derselben privaten secrets.yaml. Das gemeinsam genutzte Paket und die Assets müssen nicht kopiert werden. Bei einem neuen Gerät wird `use_address` nicht benötigt.

## 2. Integration installieren

Kopiere `custom_components/dodena_akudiko/` nach `/config/custom_components/dodena_akudiko/` in Home Assistant und starte Home Assistant neu. Füge anschließend unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** „DODENA AKUDIKO“ hinzu. Die ESPHome-Integration bleibt installiert.

Das Repository ist für die HACS-Verzeichnisstruktur vorbereitet. Für HACS-Veröffentlichung müssen die tatsächlichen GitHub-Adressen der Dokumentation und des Issue-Trackers sowie der Repository-Codeowner im Manifest ergänzt werden. Ohne diese Angaben manuell installieren.

## 3. Raumverwaltung

Öffne die Optionen der AKUDIKO-Integration:

1. **Raumfreigaben und Privatquartiere:** Alle Räume, die von AKUDIKO gesteuert werden dürfen, explizit als gemeinschaftlich oder privat klassifizieren. Alle übrigen Räume bleiben gesperrt. Markiere auch Privatquartiere, die noch keinen AKUDIKO haben.
2. **Entitäten freigeben:** Optional können die gewünschten direkten Gerätedomänen automatisch freigegeben werden. Einzelne Entitäten lassen sich zusätzlich freigeben oder explizit sperren; Sperren haben immer Vorrang. Möglich sind Lampen, Schalter, Thermostate, Sensoren, Auswahllisten (Dropdowns) und Zahlenwerte. Entitäten ohne Gerät, z. B. Helfer, Template-Entitäten und virtuelle Thermostate, sind ebenfalls möglich, siehe unten. Lichtgruppen sind mit Einzelfreigabe möglich (Abschnitt 4). Andere Gruppen, Skripte, Szenen, Automationen, Konfigurationsentitäten und Administratoraktionen sind nicht Teil dieser API. Kontrolliere, dass ausgewählte Schalter keine raumübergreifenden Automationen auslösen.
3. **AKUDIKO hinzufügen oder bearbeiten:** Wähle das ESPHome-Gerät „AKUDIKO Wohnzimmer“. Der gewählte Raum muss mit der Gerätezuordnung in Home Assistant übereinstimmen. Maximal ein AKUDIKO pro Raum. Die Ankerkoordinaten zunächst deaktiviert lassen, bis sie vermessen sind.
4. **Temperaturfühler und Thermostat** werden am AKUDIKO eingestellt: In den Geräteeinstellungen des ESPHome-AKUDIKOs „Raum Temperaturfuehler Entity-ID“ (`sensor.…`) und „Raum Thermostat Entity-ID“ (`climate.…`) eintragen und „Raumzuordnung uebernehmen“ drücken; der AKUDIKO startet neu. Beide Felder sind optional. Damit Minus/Plus am Display wirken, muss das Thermostat im selben Bereich wie der AKUDIKO liegen und unter „Entitäten freigeben“ freigegeben sein.

### Entitäten ohne Gerät

1. Die Entität braucht eine eindeutige ID. Über die Oberfläche angelegte Helfer haben sie immer, in YAML angelegte Entitäten nur mit `unique_id`.
2. In den Einstellungen der Entität den **Bereich** wählen. Ohne Gerät ist das die einzige Raumangabe.
3. In AKUDIKO unter „Entitäten freigeben“ **einzeln** auswählen. Die automatische Freigabe eines Gerätetyps genügt bei Helfern bewusst nicht. Ausnahme: Ein Schalter oder eine Steckdose, als Licht angezeigt („Als anderen Gerätetyp anzeigen“), gehört zu seinem Gerät und wird wie eine Lampe behandelt.

Template-Schalter und in andere Typen als Licht umgewandelte Schalter können beliebige Aktionen auslösen, auch in anderen Räumen. Nur freigeben, wenn ihre Wirkung bekannt ist.

Der Touchscreen sendet ausschließlich ein natives ESPHome-Geräteereignis, keine direkte service/action-Anfrage an climate.set_temperature. Die Zuordnung wird vom Event-Entity im HA-Register abgeleitet. Ist die Integration nicht eingerichtet, das Thermostat nicht freigegeben oder einem anderen Bereich zugeordnet, bleibt die Aktion gesperrt. Beim Einschalten gilt wieder die vorherige Betriebsart, nach einem HA-Neustart „heat“ oder die erste verfügbare. Thermostate ohne die Betriebsart „off“ lassen sich nicht ausschalten; ob im ausgeschalteten Zustand Frostschutz besteht, hängt vom Gerät ab. Bei fehlender Bestätigung spielt die Firmware den vorhandenen Fehlerton. Der bisherige Sollwertbereich 5–30 °C und die Thermostatgrenzen gelten weiterhin.

## 4. Mistral / Sprachsteuerung: WICHTIG

Verwende einen eigenen AKUDIKO-Sprachassistenten bzw. eine dafür vorgesehene Assist-Pipeline. Aktiviere in der Mistral-Konversation unter den Home-Assistant-APIs **ausschließlich DODENA AKUDIKO – Raumsteuerung**. Deaktiviere „Device control“, „Home Assistant“, „ESPHome Device Builder“, Spook, Frigate und andere APIs mit Steuerzugriff. Deaktiviere die Option „Befehle bevorzugt lokal behandeln“ / „Prefer handling commands locally“, sofern sie angeboten wird. Weise diese Pipeline den AKUDIKOs zu. Nicht die Standard-Assist-Pipeline als Steuerungs-Fallback verwenden.

Die AKUDIKO-API erhält die Geräte-ID vom Home-Assistant-Sprachkontext; das Modell kann keinen anderen AKUDIKO als Ursprung angeben. Die Integration erlaubt nur registrierte, eindeutig zugeordnete AKUDIKOs, explizit freigegebene Einzelentitäten und direkte unterstützte Aktionen. Eigene private und gemeinsam genutzte Räume sind erlaubt; fremde Privatquartiere sind standardmäßig gesperrt. Eine administrativ erteilte, zeitlich begrenzte Autorisierung kann ausschließlich einzelne explizit freigegebene Entitäten eines fremden Privatbereichs freischalten. Erlaubte Funktionen: Zustand lesen, Licht/Schalter ein- und ausschalten, alle freigegebenen Lichter eines Raums schalten, einzelnen aktiven Celsius-Sollwert einstellen, Option einer Auswahlliste wählen, Zahlenwert innerhalb seiner Grenzen setzen, Ansicht auf dem anfragenden AKUDIKO öffnen. Bei verweigerten Tool-Aufrufen wird die vorhandene lokale Fehlerton-Funktion des anfragenden AKUDIKOs direkt ausgelöst. Die Modellantwort soll genau `AKUDIKO_DENIED` sein, wenn eine Anfrage nicht ausgeführt werden kann. Allgemeine Wissensfragen können weiterhin vom Modell beantwortet werden.

### Licht und Wecker ohne Sprachmodell

Die Integration stellt den Gesprächsagenten „AKUDIKO“ bereit. Er führt Sätze wie „Licht an“, „Licht aus“, „Mach das Licht in der Küche aus“, „Küchenlicht an“ oder „Stelle Wecker 1 auf 20:25“ sofort selbst aus. Alles andere gibt er unverändert an das gewählte Sprachmodell weiter, ebenso alle Anfragen, die nicht von einem AKUDIKO kommen.

1. In den AKUDIKO-Optionen „Sprachassistent und Sprachmodell“ öffnen und das Sprachmodell wählen, z. B. Mistral.
2. Unter **Einstellungen → Sprachassistenten** beim Assistenten der AKUDIKOs als Konversationsagent „AKUDIKO“ wählen.

Die Einstellungen des Sprachmodells, insbesondere die ausschließlich aktive AKUDIKO-API, bleiben erforderlich. Es gelten dieselben Räume und Freigaben. Hat ein Raum gar kein Licht, sagt AKUDIKO das. Bei Sätzen über Licht („Licht“, „Lampe“, „heller“, „dunkler“) wird nie ein Schalter eingeschaltet, auch nicht durch das Sprachmodell. Lampen an Steckdosen in Home Assistant mit „Als anderen Gerätetyp anzeigen“ als Licht anlegen. Heizgeräte nie als Licht anlegen und in AKUDIKO sperren.

Lässt sich kein Licht des Raums schalten, nennt der AKUDIKO den Grund, z. B. „Deckenlampe ist in AKUDIKO nicht freigegeben“. Die Entity-IDs stehen im Protokoll von Home Assistant.

### Sprachprotokoll

In den AKUDIKO-Optionen „Sprachassistent und Sprachmodell“ lässt sich das **Sprachprotokoll** einschalten. Unter **Einstellungen → System → Protokolle** stehen dann Zeilen mit „Sprachprotokoll“: Raum, erkannter Satz, Antwort, Aktionen des Sprachmodells und der Grund einer Ablehnung.

Das Protokoll ist standardmäßig aus. Es enthält, was an den AKUDIKOs gesagt und geantwortet wird, auch Namen und Aufenthaltsorte. Nur zur Fehlersuche einschalten, die Bewohner informieren und Auszüge vor dem Weitergeben prüfen.

**Lichtgruppen** (auch Räume von Philips Hue) müssen unter „Freigegebene Einzelentitäten“ stehen; die Freigabe des Gerätetyps genügt nicht. Alle Lampen der Gruppe brauchen einen Bereich, den der AKUDIKO schalten darf, und dürfen nicht gesperrt sein. Die Gruppe selbst braucht ebenfalls einen Bereich.

### Wecker per Sprache

| Befehl | Wirkung |
|---|---|
| „Stelle Wecker 1 auf 20:25“ | Stellt die Zeit und schaltet den Wecker ein |
| „Stelle einen Wecker auf 7 Uhr“, „Weck mich um 7 Uhr“ | Verwendet den ersten ausgeschalteten Wecker und nennt ihn |
| „Wecker 1 an“, „Wecker 1 aus“ | Schaltet den Wecker ein oder aus |
| „Wecker aus“ | Schaltet den einzigen aktiven Wecker aus; bei mehreren fragt der AKUDIKO nach der Nummer |

Die Befehle gelten für die Wecker des gefragten AKUDIKOs. Die Wochentage bleiben, wie sie eingestellt sind. Klingelt der Wecker deshalb nicht innerhalb von 24 Stunden, nennt der AKUDIKO den Tag. Andere Formulierungen wie „halb acht“ versteht das Sprachmodell.

### Befehle ohne Raumangabe

Mistral erfährt den Raum des gefragten AKUDIKOs. „Licht an“ schaltet dort alle freigegebenen Lichter, „Licht in der Küche aus“ die eines erlaubten anderen Raums. Lampen, die in Home Assistant als Schalter angelegt sind, über ihren Namen ansprechen. Wird ein Befehl nur teilweise ausgeführt, ertönt der Fehlerton.

### Bestätigung mit einem Signalton

Ausgeführte Befehle bestätigt der AKUDIKO nur mit einem kurzen Ton. Fragen und Befehle mit einer zusätzlichen Frage werden gesprochen beantwortet. Das Modell antwortet dafür genau mit `AKUDIKO_OK`. Enthält der System-Prompt des Konversationsagenten eine eigene Anweisung zur Bestätigung, z. B. „briefly confirm the action taken“, diese entfernen. AKUDIKOs mit älterer Firmware bestätigen weiterhin gesprochen.

### Ansichten per Sprache öffnen

„Computer, zeige mir die Ortung“ oder „zeige mir die Temperatur“ öffnet die passende Ansicht auf dem AKUDIKO, der gefragt wurde. Möglich sind Uhr, Raumklima, Wecker, Ortung, Wetter und Über. Eine Ansicht öffnet sich nur, wenn ausdrücklich etwas gezeigt oder geöffnet werden soll; „Wie spät ist es?“ oder „Wie warm ist es?“ wird gesprochen beantwortet. Zusätzliche Sätze oder Automationen sind nicht nötig, solange die Pipeline die AKUDIKO-API verwendet.

Dieselbe Auswahl steht als Entität „AKUDIKO Bildschirm“ am AKUDIKO bereit, z. B. für eigene Automationen.

### Anfragen zur eigenen Person

„Zeige mir, wo ich bin“ öffnet die Ortung mit dem eigenen Beacon, „Wo bin ich?“ wird gesprochen beantwortet. Als eigener Beacon gilt der, der dem gefragten AKUDIKO am nächsten ist. Die Stimme wird nicht erkannt: Liegt ein fremder Beacon näher, wird dieser verwendet. Berücksichtigt werden nur Beacons und AKUDIKOs mit freigegebener Ortungsansicht (Abschnitt 9). Bei der gesprochenen Antwort erhält das Sprachmodell Name, Raum, Deck und die Angabe, ob der Raum unsicher ist.

### Fragen nach anderen Personen

„Wo ist Anna?“ wird gesprochen beantwortet, „Zeige mir, wo Anna ist“ öffnet die Ortung mit ihrem Beacon. Der Vorname genügt, solange er eindeutig ist. Bei mehreren Beacons zählt der mit dem besten Empfang.

| Lage | Antwort |
|---|---|
| Beacon wird empfangen | Raum, bei unsicherer Ortung mit „vermutlich“ |
| Kein Empfang, Person ist in Home Assistant zuhause | zuhause |
| Kein Empfang, Person ist in einer Zone | Name der Zone |
| Kein Empfang, Person ist abwesend | unterwegs |
| Zustand der Person unbekannt | Standort nicht bekannt |

Auskunft gibt es nur an AKUDIKOs mit freigegebener Ortungsansicht und nur über Personen, deren Beacon für die Ortsanzeige freigegeben ist (Abschnitt 9). Das gilt auch für Zuhause und Zonen, die meist vom Handy stammen. Ohne zugeordnete Person gilt die Beacon-ID als Name. Name und Aufenthaltsort erhält dabei das Sprachmodell.

**Berechtigungsgrenze:** Die Integration schützt den eigenen Steuerungsweg. Sie ersetzt nicht Home Assistants globale Zugriffskontrolle oder die Konfiguration anderer Assist-Pipelines und kann keine unabhängigen Aktionen/Automationen, direkten Dashboardzugriffe, fremde APIs oder absichtlich missbräuchlich programmierte Geräte überwachen. Die Registrierung und Freigabe darf nur von Admins gepflegt werden; ESPHome-Keys privat halten. Für die AKUDIKOs muss die exklusive API/Pipeline eingerichtet sein, bevor die Privatquartier-Sperre beansprucht wird. Die Rückmeldung hängt von der korrekten Übermittlung des Sprachkontexts durch den verwendeten Conversation Agent ab. Bei fehlender Geräte-ID wird der Steuerungszugriff verweigert. Eine zugewiesene private Kammer ohne AKUDIKO bleibt für alle anderen AKUDIKOs gesperrt.

## 5. Update auf 0.1.28 / 0.1.14

Den Ordner `custom_components/dodena_akudiko/` kopieren und Home Assistant neu starten. Den Ordner `esphome/akudiko/` kopieren, eigene Töne danach erneut darüberkopieren und alle AKUDIKOs neu flashen. Die Auswahl „Pod“ beim Wecker-Modus heißt danach „AKUDIKO“; Automationen, die sie setzen, anpassen.

## 6. Display und Bedienung

Horizontal wischen wechselt zyklisch durch sechs Ansichten. Die Anzeige verwendet zwei Rahmen: den Winkel mit farbigem Band oben, links und unten sowie den Doppelwinkel mit zwei Feldern für das Raumklima. Touchflächen verwenden dieselbe Geometrie wie die Darstellung.

| Ansicht | Anzeige und Bedienung |
|---|---|
| Uhr | Zeit, Datum, Wochentag, Profilname, nächster Wecker, Sekundenbalken; sind mehrere Wecker aktiv, zeigt das Feld unter WLAN z. B. 1/3 und wechselt beim Antippen zum nächsten, nach 30 Sekunden erscheint wieder der nächste fällige; sonst tippen für Assist, nach oben oder unten wischen wechselt zwischen Uhrzeit und Sternzeit |
| Raumklima | Isttemperatur und Sollwert; Minus/Plus bei freigegebenem Thermostat; das Feld unten links zeigt AN oder AUS und schaltet das Thermostat |
| Wecker | Titel oben wechselt den Wecker; POD/BLE wählt den Modus; TAGE wechselt das Tagesmuster; auf den Stunden oder Minuten nach oben oder unten wischen stellt sie, −5/+5 ändert die Zeit um fünf Minuten; Feld unten rechts schaltet AN/AUS |
| Ortung | Drehender 3D-Würfel oder Deckliste, Karte und Zoom; siehe unten |
| Wetter | Aktuelles Wetter, die nächsten fünf Stunden und der nächste Tag |
| Über | Firmwareversion und ESPHome-Version |

Das linke blaue Feld zeigt die Verbindung. Es wird rot und nennt WLAN oder HA, wenn diese Verbindung fehlt.

Ereignisansichten: Startanimation, Sprachdialog, Autorisierung, roter und gelber Alarm, klingelnder Wecker, abgelehnte Anfrage (Hinweis und vorhandener Fehlerton), Verbindung/System. Hausalarm hat Vorrang vor Wecker und Sprachdialog. Die Startanimation läuft bis zur Verbindung und einem vollständigen Durchlauf, jedoch mit einem Offline-Timeout. Die Verbindungsansicht erscheint kurz bei API-Verbindungsänderungen.

### Taste auf der Rückseite, Private Mode, Night Mode

| Bedienung | Wirkung |
|---|---|
| Einmal drücken | Private Mode an oder aus |
| Zweimal drücken | Night Mode an oder aus |
| 1 Sekunde halten | Display aus oder an |

Ein einzelner Druck wirkt nach etwa 0,4 Sekunden, weil der AKUDIKO auf einen zweiten wartet. Jeder Wechsel hat einen eigenen Ton, beim Display nur das Ausschalten.

Im **Private Mode** steht oben in Rot „PRIVAT“. Das Aktivierungswort ist aus und das Mikrofon stummgeschaltet, auch gegenüber Anforderungen aus Home Assistant und für den Mikrofontest. Nur ein Tippen auf den Uhrenbildschirm öffnet es für eine Anfrage, bis diese verstanden wurde; Rückfragen werden dort erneut per Tippen beantwortet. Uhr, Wecker, Durchsagen, Touch-Bedienung und Ortung laufen weiter. Der Schalter „Private Mode“ in Home Assistant schaltet ihn ebenfalls ein **und aus**; wer diesen Schalter bedienen darf, kann also auch das Mikrofon wieder freigeben. Die Sperre erfolgt in der Firmware und trennt das Mikrofon nicht elektrisch.

Der **Night Mode** zeigt alle Ansichten im LCARS-Aufbau in dunklem Rot auf Schwarz, auch den Hausalarm; welcher Alarm gilt, steht als Wort da. Die Helligkeit wird auf den Wert „Night Mode Helligkeit“ (Vorgabe 40 %) gesenkt und beim Ausschalten auf den vorherigen Wert zurückgesetzt. Der Schalter „Night Mode“ eignet sich für Zeitpläne; er schaltet ein dunkles Display nicht ein, sein Ton erklingt aber auch dann.

Beide Zustände bleiben nach einem Neustart erhalten. Bei **dunklem Display** schaltet ein Antippen nur die Anzeige ein. Ein klingelnder Wecker und ein Hausalarm schalten sie ebenfalls ein. Nach einem Neustart ist sie an. Die Taste nicht gedrückt halten, während der AKUDIKO startet: Er wartet dann auf eine Übertragung per USB.

### Sprachanruf

„Rufe Lukas an“ oder „Lukas anrufen“ ruft eine Person, „Rufe im Büro an“ den AKUDIKO eines Raums. Für Personen muss ein Beacon mit Einwilligung registriert sein; gewählt wird der AKUDIKO, der ihn gerade am stärksten empfängt, sonst der, der ihn in den letzten 10 Minuten zuletzt empfangen hat. Andere Formulierungen wie „Ich möchte mit Lukas telefonieren“ versteht das Sprachmodell.

| Lage | Bedienung am Display |
|---|---|
| Du rufst an | ABBRECHEN |
| Es klingelt | JA nimmt an, NEIN lehnt ab |
| Verbunden | Zum Sprechen die große Fläche halten und bei „JETZT SPRECHEN“ reden; BEENDEN unten rechts |

- Ton wird erst nach der Annahme und nur bei gehaltener Fläche übertragen, auch im Private Mode.
- Die Sprache geht verschlüsselt (AES-GCM, neuer Schlüssel je Anruf) direkt von AKUDIKO zu AKUDIKO über UDP-Port 6060; Home Assistant erhält keinen Ton. Beide AKUDIKOs müssen sich im Netz direkt erreichen.
- Den Schlüssel überträgt Home Assistant über die ESPHome-API. Die API-Verschlüsselung im Geräteprofil muss aktiv bleiben.
- Ohne Antwort endet der Anruf nach 30 Sekunden, ein Gespräch nach 2 Minuten Stille. Ein Alarm beendet den Anruf.
- Rufton: Substitution `call_sound`, Lautstärke „Anrufton Lautstaerke“. Ein Anruf ist wie ein Alarm auch bei stumm geschaltetem Lautsprecher hörbar.

### Ortung

| Feld | Funktion |
|---|---|
| ZIEL 1/3 (unten links) oder Titel oben | Nächster freigegebener Beacon |
| Hoch / runter wischen | In Deckliste und Karte ein Deck höher oder tiefer |
| LISTE / 3D (links) | Wechsel zwischen Würfel und Deckliste; die Auswahl bleibt gespeichert |
| KARTE (unten rechts) | Grundriss des aktuellen Decks; dort öffnet Tippen auf den Grundriss den Zoom |
| ZURÜCK / KARTE (unten rechts) | Eine Ebene zurück |

Ist der Beacon einer Person zugeordnet, steht deren Name statt der Beacon-ID an der vermuteten Position. Hat eine Person mehrere Beacons, erscheinen nur die mit Empfang. Wird keiner empfangen, bleibt der zuletzt empfangene als Ziel wählbar. Ein gewähltes Deck bleibt stehen, bis erneut gewischt, der Beacon gewechselt oder die Ansicht verlassen wird. Unten steht dann, auf welchem Deck sich das Ziel befindet.

Das blaue Feld links zeigt, wie viele Anker den Beacon empfangen, z. B. 4/6. Gefüllte Sterne sind empfangende Anker, leere empfangen den Beacon gerade nicht. Ein Ziel mit weißem Punkt ist eine gemessene Position, ein leerer Ring nur eine Näherung. Nach zwei Minuten ohne Berührung kehrt die Anzeige zur Uhr zurück. Die Einrichtung beschreibt Abschnitt 9.

### Sternzeit

Die ersten beiden Ziffern sind das Jahr, der Rest ist der vergangene Anteil des Jahres von 0 bis 999,9. Beispiel: 24.12.2026, 14:46 Uhr = 26979.8. Der AKUDIKO merkt sich die Auswahl.

### Lautstärke der Signaltöne

Jeder Ton hat in den Geräteeinstellungen einen eigenen Regler. Halber Wert klingt etwa halb so laut.

| Regler | Bereich | Vorgabe |
|---|---|---|
| Sprachbereitschaft Lautstaerke | 0–100 % | 20 % |
| Fehlerton Lautstaerke | 0–100 % | 25 % |
| Bestaetigungston Lautstaerke | 0–100 % | 25 % |
| Testton Lautstaerke | 0–100 % | 50 % |
| Begruessung Lautstaerke | 0–100 % | 60 % |
| Wecker Lautstaerke | 30–100 % | 80 % |
| Anrufton Lautstaerke | 0–100 % | 70 % |
| Alarm Gelb Lautstaerke | 30–100 % | 100 % |
| Alarm Rot Lautstaerke | 50–100 % | 100 % |

Bei 0 % ist der Ton aus. Die Lautstärke des Lautsprechers in Home Assistant gilt für Medien, Durchsagen und Sprachantworten. Eine Stummschaltung unterdrückt Bereitschafts-, Bestätigungs- und Fehlerton, nicht aber Wecker und Hausalarm.

### Begrüßung nach dem Einschalten

Wird ein AKUDIKO eingesteckt oder neu gestartet und ist ein Beacon höchstens etwa 2 m entfernt, begrüßt der AKUDIKO die Person mit Namen, z. B. „Guten Morgen, Geoffrey.“ Mehrere Personen werden gemeinsam begrüßt.

| Uhrzeit | Begrüßung |
|---|---|
| 5–11 Uhr | Guten Morgen |
| 11–18 Uhr | Guten Tag |
| 18–23 Uhr | Guten Abend |
| 23–5 Uhr | Keine |

- Der Name stammt von der Person, der der Beacon zugeordnet ist (Abschnitt 9), sonst wird die Beacon-ID gesprochen.
- Es begrüßt nur der AKUDIKO, der dem Beacon am nächsten ist, einmal je Start und innerhalb der ersten Minute nach der Verbindung. Eine unterbrochene WLAN-Verbindung löst keine Begrüßung aus.
- Gesprochen wird mit der Stimme der Assist-Pipeline des AKUDIKO. „Begruessung Lautstaerke“ auf 0 % schaltet die Begrüßung für diesen AKUDIKO ab.
- Für eine passende Entfernung den Beacon kalibrieren (Abschnitt 9).

### Aktivierungswort

„Computer Modellsprache“ muss zur Aussprache passen:

| Auswahl | Erkennt |
|---|---|
| Deutsch | Deutsche Aussprache |
| Englisch (US) | Englische Aussprache |
| Deutsch + Englisch | Beide Aussprachen, mit etwas höherem Risiko für Fehlauslösungen |

Die „Mikrofon Pegelautomatik“ hält die Verstärkung zwischen 36 und 54 dB. Ein einzelnes lautes Geräusch verändert sie nicht. Bei wiederholter Übersteuerung sinkt sie um 6 dB und kehrt in ruhigen Phasen auf mindestens 48 dB zurück. Laufende Gespräche oder Fernsehton im Hintergrund verschlechtern die Erkennung deutlich; den AKUDIKO möglichst nicht neben Lautsprecher stellen. Die Empfindlichkeit lässt sich mit „Computer Erkennungsschwelle“ anpassen: niedriger bei ausbleibender Erkennung, höher bei Fehlauslösungen.

## 7. Wecker

Drei lokale Zeitpläne pro AKUDIKO sind in den Geräteeinstellungen und auf dem Weckerbildschirm verfügbar. Zeitwert ist die Minute des Tages (390 = 06:30). Tagesmaske: Montag = 1, Dienstag = 2, Mittwoch = 4, Donnerstag = 8, Freitag = 16, Samstag = 32, Sonntag = 64. 0 bedeutet einmalig, 31 Mo–Fr, 96 Wochenende, 127 täglich. Die Touch-Auswahl schaltet zwischen diesen vier Mustern; individuelle Kombinationen sind unter den HA-Entitäten einstellbar. Nach einmaligem Auslösen wird der betreffende Plan deaktiviert. Eine geänderte Weckzeit gilt auch am selben Tag, wenn der Plan heute schon geklingelt hat.

Der Alarm beginnt mit der Hälfte der eingestellten „Wecker Lautstaerke“ und erreicht nach 30 Sekunden den vollen Wert; STOP beendet ihn und „5 min“ aktiviert Schlummern. Nach fünf Minuten ununterbrochenem Klingeln endet er automatisch. Er klingelt auch bei stummgeschaltetem oder leise gestelltem Lautsprecher; danach gelten dessen Einstellungen wieder.

Jeder Plan kann AKUDIKO oder Beacon verwenden. Bei Beacon-Modus muss die Entität „AKUDIKO Wecker Beacon-ID“ den passenden zentral registrierten Beacon enthalten. Wenn die Integration keine ausreichend plausible frische Position erhält, der nächste AKUDIKO nicht ausdrücklich erlaubt oder nicht erreichbar ist oder keine Startbestätigung kommt, klingelt nach etwa fünf Sekunden der ursprüngliche AKUDIKO. Bei unklarer Netzwerklage können beide AKUDIKOs klingeln; es ist keine garantierte akustische Empfangsbestätigung. Keine Router- oder Internetausfälle können durch einen Beacon behoben werden. Ohne gültige Uhrzeit (insbesondere nach Stromverlust ohne HA-Zeitsynchronisation) kann ein lokaler Wecker nicht zuverlässig auslösen.

## 8. Privatquartiere, temporäre Autorisierung

Die ursprüngliche Raumgrenze bleibt wirksam. In HA **Entwicklerwerkzeuge → Aktionen** stehen drei Admin-Aktionen zur Verfügung:

- `dodena_akudiko.issue_authorization`: Ursprungspod, fremden Privatbereich und Dauer (1–15 Minuten) wählen. Die Antwort enthält sechs zufällig erzeugte Buchstabierwörter/Ziffern (zum Beispiel „ALPHA BRAVO FOXTROTT 8 9 CHARLIE“). Der Einmalcode gilt 120 Sekunden.
- `dodena_akudiko.redeem_authorization`: denselben AKUDIKO, Bereich und Code im lokalen, authentifizierten Administratordialog eingeben. Nur einzeln freigegebene Entitäten werden freigeschaltet; Sperren, Regeln für Gruppen, lokale Touchsteuerung und zulässige Gerätetypen bleiben wirksam.
- `dodena_akudiko.revoke_authorization`: Freigabe und offenen Code sofort für AKUDIKO/Bereich widerrufen.

Nach fünf Fehlversuchen pro AKUDIKO innerhalb von zwei Minuten wird die Eingabe gesperrt. Codes werden innerhalb der Integration nur als HMAC gespeichert. Aus Sicherheitsgründen keine Aufnahme oder Weitergabe an Mistral / Cloud-STT: Die Code-Eingabe per Sprache bleibt deaktiviert, bis ein vertrauenswürdiger lokaler Verifikationsweg eingerichtet ist. HA-eigene Aufrufprotokolle/Traces können Aktionsdaten enthalten; nur den Admin-Dialog verwenden und Codes nicht unnötig historisieren. Neustart oder Optionsänderung löscht offene Codes und Freigaben.

## 9. Beacon, Ortung und Raspberry Pi als weiterer Anker

Beacons werden ausschließlich in der Integration angelegt. In ESPHome ist keine Einstellung nötig: Die Integration überträgt die Registrierungen an alle AKUDIKOs, auch nach einem AKUDIKO-Neustart. Die AKUDIKOs messen dann automatisch.

1. **Beacon registrieren:** In den Integrationsoptionen „Beacon registrieren / widerrufen“ eine Beacon-ID (Kleinbuchstaben, Zahlen, Bindestrich/Unterstrich), zuständigen AKUDIKO (nur dessen Beacon-Wecker folgt diesem Beacon), erlaubte Alarm-Zielpods und ausdrückliche Einwilligung angeben. „Neuen Beacon mit MAC registrieren“ eignet sich für Sender mit fester BLE-MAC. „Neuen iBeacon registrieren“ verwendet stattdessen UUID, Major und Minor und funktioniert auch bei wechselnder MAC, z. B. mit dem BLE-Sender der Home-Assistant-App für Android. Bis zu zehn Beacons sind möglich. Zum Bearbeiten den vorhandenen Beacon auswählen; ohne Einwilligung wird er entfernt.
2. **Anker vermessen:** Unter „AKUDIKO hinzufügen oder bearbeiten“ für jeden AKUDIKO X/Y/Z in Metern eintragen und „Anker vermessen“ aktivieren.
3. **Beacon kalibrieren:** Beacon mit freier Sicht 1 m vor einen AKUDIKO legen, mindestens eine Minute warten und „Beacon in 1 m Abstand kalibrieren“ ausführen. Der gemessene Pegel wird als Referenz übernommen. Referenz und Pfadverlustexponent lassen sich im Beacon-Dialog auch von Hand eintragen.

Ein Beacon wird nur empfangen, solange er sendet. Viele Uhren und Kopfhörer senden nicht, während sie mit dem Handy verbunden sind; die Ortung zeigt dann „KEIN EMPFANG“.

**Beacon der Home-Assistant-App (Android) wird nicht erkannt:** Häufig ist in der App die niedrigste Sendeleistung („Ultra Low“) eingestellt, die nur sehr kurze Entfernungen überbrückt.

1. In der App unter **Einstellungen → Companion App → Sensoren verwalten → BLE Transmitter** die Übertragung einschalten und die Sendeleistung auf „Medium“ oder „High“ stellen. „High“ belastet den Akku stärker. Ist die Übertragung auf bestimmte WLANs beschränkt, muss das eigene dabei sein.
2. Die Kennung des Sensors hat die Form `UUID-Major-Minor`. Im Beacon-Dialog die drei Teile getrennt eintragen.
3. Der App in Android die uneingeschränkte Akkunutzung erlauben.
4. Handy neben den AKUDIKO legen und eine Minute warten. „AKUDIKO Anker Status“ am AKUDIKO nennt dann die Beacon-ID.
5. Danach neu kalibrieren, weil sich der Pegel mit der Sendeleistung ändert.

Die Entität „AKUDIKO Anker Status“ nennt den jeweils nächsten fehlenden Schritt:

| Status | Bedeutung |
|---|---|
| Kein Beacon | Kein Beacon mit Einwilligung registriert |
| Nicht vermessen | Für diesen AKUDIKO fehlen die Koordinaten |
| Beacon offen | Beacon noch nicht kalibriert |
| Kalibriert | Anker vermessen und Beacon kalibriert, unabhängig vom aktuellen Empfang |

Jeder AKUDIKO misst alle 30 Sekunden für fünf Sekunden, bei geöffneter Ortungsansicht und kurz nach dem Start alle 10 Sekunden. Bei Sprach- oder Alarmaktivität wird die Messung unterbrochen; der Schalter „AKUDIKO Anker Messung“ schaltet sie ganz ab. Nicht registrierte BLE-Geräte werden weder gespeichert noch gemeldet. Nur aktuelle Messwerte werden zentral verarbeitet; die HA-Recorder-Konfiguration kann die Entitäten „AKUDIKO Anker Messwerte“ und „AKUDIKO Beacon Liste“ historisieren, bei Bedarf ausschließen.

**Weitere ESPHome-Geräte als Anker:** Die DODENA Smart Scale misst ab Version 0.2.0 Beacons wie ein AKUDIKO. Das Gerät in Home Assistant hinzufügen, dann in AKUDIKO „Weiterer Anker (z. B. Waage)“ öffnen, das Gerät wählen und Bereich, Deck und bei Bedarf die gemessenen X/Y/Z-Koordinaten eintragen. Ein Bereich darf mehrere solche Anker und zusätzlich einen AKUDIKO enthalten. Der Anker erhält die Liste der registrierten Beacons und meldet nur deren Signalstärke. Er nimmt keine Sprachbefehle, Alarme oder Begrüßungen an. „Aktiv“ ausschalten entfernt ihn und löscht die Liste auf dem Gerät. Weicht die Entfernung am neuen Anker deutlich ab, die RSSI-Korrektur anpassen.

Für den **Raspberry Pi mit HAOS**: In HA Bluetooth aktivieren, dann in AKUDIKO „Raspberry Pi Anker“ den lokalen Adapter anhand seiner Bluetooth-Quelle auswählen, Bereich und gemessene X/Y/Z-Koordinaten eintragen. Das verwendet HA's per-Quell-Advertisement-API, keine zusätzliche ESPHome-Firmware auf dem Pi. Der Pi kann mehrere registrierte Beacon-Adressen sehen. Falls Adapter oder Quelle nicht verfügbar sind, gibt es keine Pi-Messwerte. Alle Anker benötigen Koordinaten im selben Bezugsrahmen in Metern.

Distanzanzeige nur bei kalibriertem Beacon; RSSI-Distanz ist eine Näherung. Für einen Beacon-Wecker werden mindestens vier räumlich nicht koplanare Anker, ausreichend frische zeitlich zusammenhängende Messwerte und eine widerspruchsarme Lösung gefordert. Bei mehrdeutiger Zuordnung oder einem nicht erlaubten nächstgelegenen AKUDIKO wird lokal geweckt. Keine Positionierungshistorie, keine Personenerkennung ohne Einwilligung.

### Ortungsansicht einrichten

1. **AKUDIKO:** Unter „AKUDIKO hinzufügen oder bearbeiten“ das Deck (-1 = KG bis 3 = DG) wählen und „Ortungsansicht auf diesem AKUDIKO freigeben“ aktivieren. Ohne Freigabe zeigt der AKUDIKO keine Orte, seine Messwerte werden aber verwendet.
2. **Beacon:** Im Beacon-Dialog „Ort dieses Beacons auf freigegebenen AKUDIKOs anzeigen“ aktivieren.
3. **Räume:** Unter „Räume für die Ortungskarte“ je Raum Deck, Ecke mit den kleinsten X-/Y-Werten, Breite, Tiefe und ein Kürzel eintragen. Alle Decks verwenden denselben Nullpunkt wie die Ankerkoordinaten. Zum Entfernen den Raum auswählen und „Raum von der Karte entfernen“ aktivieren.
4. **Raspberry Pi:** Im Dialog des Pi-Ankers ebenfalls das Deck wählen.

| Vorhandene Anker | Anzeige |
|---|---|
| Ein Anker mit Deck | Deck und Raum des Ankers; bei mehr als etwa 4 m Entfernung als unsicher gekennzeichnet |
| Zwei Anker mit Koordinaten auf dem Deck | Zusätzlich angenäherter Ort (Ring) |
| Drei oder mehr Anker mit Koordinaten auf dem Deck, nicht auf einer Linie, und kalibrierter Beacon | Gemessene Position mit geschätzter Abweichung |

Das Deck ist das des Ankers mit dem stärksten Empfang. Wände, Decken und Körper dämpfen das Signal; Abweichungen von mehreren Metern oder ein falsches Deck sind möglich. Die Ansicht eignet sich nicht für Sicherheits- oder Aufsichtszwecke. Der Beacon-Wecker verwendet weiterhin seine strengere eigene Berechnung.

Home Assistant sendet Orte nur an AKUDIKOs mit geöffneter Ortungsansicht. Diese Übertragung wird nicht im Verlauf gespeichert; der AKUDIKO verwirft sie beim Schließen der Ansicht. Räume werden nur gespeichert, wenn für den Beacon ein Gerätetracker aktiviert ist.

Ohne Daten nennt der AKUDIKO den Grund:

| Anzeige | Abhilfe |
|---|---|
| NICHT EINGETRAGEN | AKUDIKO in AKUDIKO hinzufügen (Abschnitt 3) |
| RAUM PRÜFEN | Der Bereich des AKUDIKOs in Home Assistant und in AKUDIKO muss übereinstimmen, als Gemeinschaftsraum oder Privatquartier eingetragen sein und darf nur einen AKUDIKO enthalten |
| POD AKTUALISIEREN | Firmware ab 0.1.21 installieren |
| NICHT FREIGEGEBEN | „Ortungsansicht auf diesem AKUDIKO freigeben“ aktivieren |
| KEIN BEACON FREI | „Ort dieses Beacons auf freigegebenen AKUDIKOs anzeigen“ aktivieren |
| WARTE AUF HA | Integration ist nicht geladen oder älter als 0.1.6: aktualisieren und Home Assistant neu starten |

### Beacon einer Person zuordnen

1. Im Beacon-Dialog „Gerätetracker mit dem Raum als Aufenthaltsort bereitstellen“ aktivieren. Es entsteht die Entität `device_tracker.beacon_<Beacon-ID>`.
2. In Home Assistant unter **Einstellungen → Personen** die Person öffnen und diesen Gerätetracker hinzufügen. Eine Person kann mehrere Beacons haben.

| Zustand | Bedeutung |
|---|---|
| Name des Raums | Raum ist bekannt |
| Name des Raums (unsicher) | Raum ist nur vermutet, siehe unten |
| Zuhause | Beacon wird empfangen, dem Anker ist kein Raum zugeordnet |
| Abwesend | Seit drei Minuten kein Empfang |

Die Person übernimmt den Raum als Zustand und zählt weiterhin zur Zone „Zuhause“, auch wenn zusätzlich das Handy zugeordnet ist. Ohne Empfang des Beacons gilt wieder das Handy. Ein neuer Raum wird erst übernommen, wenn er sich 30 Sekunden lang bestätigt.

**Unsichere Ortung:** Der Raum des nächsten AKUDIKOs wird auch dann übermittelt, wenn dieser mehr als etwa 4 m entfernt oder der Beacon nicht kalibriert ist. Er ist dann gekennzeichnet: im Gerätetracker als „Küche (unsicher)“, auf dem AKUDIKO als „KÜCHE?“, in der Sprachantwort mit „vermutlich“. Auch ein Wechsel zwischen sicher und unsicher gilt im Gerätetracker erst nach 30 Sekunden. Die Attribute `room` (Raumname ohne Zusatz) und `unsure` eignen sich für Automationen; ein Vergleich des Zustands mit „Küche“ trifft bei unsicherer Ortung nicht zu.

**Bestehende Automationen prüfen:** Wer den Zustand der Person mit „home“ vergleicht, erhält jetzt z. B. „Küche“. Stattdessen die Zone „Zuhause“ abfragen. Für andere Personen den Gerätetracker nur mit deren Einverständnis aktivieren, da Home Assistant den Raumverlauf speichert.

## 10. Wetter

In den AKUDIKO-Optionen „Wetterquelle für die AKUDIKOs“ eine Wetter-Entität wählen, z. B. die der Integration Open-Meteo. Sie muss eine stündliche und eine tägliche Vorhersage liefern. Die Integration überträgt die Daten an alle AKUDIKOs; die AKUDIKOs selbst rufen nichts aus dem Internet ab.

## 11. Hausalarm und Flurlicht

In AKUDIKO-Optionen „Hausalarm und Flurlicht“ die vorhandenen HA-Rauchmelder (binary_sensor mit device_class smoke) und die Flur-Lichtbänder (light) auswählen. Rauch löst auf allen korrekt registrierten und erreichbaren AKUDIKOs Rot aus. Das Flurlicht wird mit 100 % Helligkeit eingeschaltet. Als gelben Alarm oder zum manuellen Rücksetzen die Admin-Aktion `dodena_akudiko.set_alert` mit Gelb bzw. Normal verwenden. Solange ein konfigurierter Melder „on“ ist, bleibt Rot gesperrt gegen Herabstufung. Beim Rücksetzen bleibt Flurlicht absichtlich an; separat ausschalten. AKUDIKOs, die sich wieder verbinden, übernehmen den aktiven Alarm.

Die mitgelieferten roten und gelben Töne der Bestätigungston sowie die Töne für Private Mode, Night Mode und Display aus sind eigene Signale. Eigene vorhandene Audiodateien können über Profilsubstitutionen `red_alert_sound`, `yellow_alert_sound`, `confirm_sound`, `private_sound`, `night_sound` und `display_off_sound` (WAV, 16 kHz, Mono, 16 Bit) konfiguriert werden. Der Weckton `alarm.wav` stammt vom Betreiber und ist kein eigenes Signal des Projekts; vor einer Veröffentlichung die Nutzungsrechte klären. Der Hausalarm ist eine zusätzliche Anzeige/Tonausgabe, kein Ersatz für eigenständig funktionierende geprüfte Rauchwarnmelder oder eine verlässliche Notbeleuchtung. Bei Strom-, WLAN-, HA- oder Hardwareausfall ist die Zusatzfunktion nicht garantiert.
