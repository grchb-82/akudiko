# DODENA AKUDIKO Desktop 0.1.0

Experimenteller Hardware-Bring-up für Spotpear XiaoZhi SpecBall V2, ESP32-S3 N16R8, Touch- und Akkuversion. Kein fertig kompiliertes BIN. ESPHome 2026.3.x ist die konservative Zielversion, da das Referenzprojekt Displayprobleme ab 2026.4 meldet. Nicht die produktive ESPHome-Installation deswegen zurückstufen; ggf. isolierte Build-Umgebung verwenden.

## Vorbereitung

1. Nur ein Gerät verwenden. Platinenrevision überprüfen. Akku geladen, USB-Datenkabel. Originalfirmware vor jedem Schreiben sichern, die Sicherung privat aufbewahren. Nicht die anderen fünf flashen, bevor die Abnahme erfolgreich ist.
2. Gesamten Ordnerinhalt in den ESPHome-Konfigurationsordner kopieren. `secrets.example.yaml` als Vorlage für Einträge in der vorhandenen `secrets.yaml` verwenden (nicht überschreiben). API-Schlüssel z.B. mit `openssl rand -base64 32`, OTA-Passwort mit `openssl rand -hex 24` lokal generieren. WLAN 2,4 GHz.
3. ESPHome Device Builder: akudiko.yaml validieren, dann Install > Manual download > Factory format. Alternativ CLI `esphome config akudiko.yaml`, `esphome compile akudiko.yaml`. Kein Flash bei Buildfehlern. Google Fonts und ESPHome-Abhängigkeiten benötigen beim Build Internet.
4. Originalflash sichern, z.B. mit esptool v5: `esptool --chip esp32s3 --port PORT read-flash 0x0 0x1000000 original.bin` (PORT ersetzen; Bootmodus gemäß Hersteller). Sicherung muss 16777216 Byte haben. Flashverschlüsselung/Secure Boot können eine Wiederherstellung einschränken. Bei unbekannter Revision oder unklarer Sicherung stoppen.
5. Factory-BIN über https://web.esphome.io/ per USB installieren. Nicht OTA-BIN als Factory-BIN verwenden. Falls erforderlich BOOT beim Verbinden gemäß Hersteller. Danach Home Assistant ESPHome-Integration hinzufügen, API-Schlüssel eingeben, Assist-Pipeline Deutsch zuweisen. Kein XiaoZhi-Konto notwendig.

## Abnahme vor weiteren Geräten

- Display: Logo, Uhr, Farben, Helligkeit. Falls invertierte Farben: Einstellung invert_colors prüfen; keine beliebigen GPIO-Änderungen.
- Touch-Zähler und BOOT-Taste prüfen. Touch/BOOT startet bzw. stoppt Assist bei verfügbarer Verbindung. Mikrofon ist nicht dauerhaft aktiv.
- Audio Test in HA auslösen (leiser kurzer synthetischer Ton); anschließend Assist mit deutscher Pipeline testen. Die Mikrofon-/Codec-Konfiguration muss praktisch bestätigt werden.
- WLAN/API-Verbindung trennen und wiederherstellen, Statusanzeige und OTA prüfen. Akku-Spannung nur diagnostisch; Teilerfaktor und Messgenauigkeit nicht kalibriert.
- Erst nach erfolgreichem Test weitere Geräte einrichten. MAC-Suffix sorgt für unterschiedliche Hostnamen. In HA Räume zuweisen; für den produktiven Ausbau pro Gerät eigene API-/OTA-Zugangsdaten verwenden.

## Bewusst noch nicht enthalten

Wakeword Computer (openWakeWord), raumbezogene Licht-/AV-Bedienseiten, zentrale Konfiguration, BLE-Trilateration, Alarmprotokolle und Flurlichtintegration folgen nach Hardwareabnahme. Keine sicherheitsrelevante Alarmfunktion in diesem Build. Kein Star-Trek-Originalaudio enthalten.

## Referenzen

- https://spotpear.cn/wiki/ESP32-S3-N16R8-AI-DeepSeek-XiaoZhi-XiaGe-Qwen-DouBao-1.28-inch-Round-LCD-BOX-TouchScreen.html
- https://github.com/RealDeco/xiaozhi-esphome/blob/main/devices/Spotpear%20Balls/Ball_v2.yaml (Hardware-Pinbelegung und Komponentenparameter)
- https://github.com/rilucca/xiaozhi-spotpear-diabetes (Kompatibilitätshinweise)

Eigenständig erstellte Konfiguration; keine vollständige Übernahme der Referenzfirmware. Build- und Hardwarevalidierung stehen aus.
