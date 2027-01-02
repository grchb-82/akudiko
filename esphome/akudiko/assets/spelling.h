#pragma once
#include <cstdint>
#include <cstring>
#include <string>

// The texts of the views are written in capitals, as LCARS wants it. The views without a frame
// use the normal spelling: every word of the list below is replaced. Names and titles from Home
// Assistant keep the spelling they have, also abbreviations that are not in the list.
namespace akudiko_spelling {
// Sorted by the capital letters.
inline constexpr const char *words[] = {
    "abbrechen", "Abbruch", "abgebrochen", "abgelaufen", "abgelehnt", "abgeschnitten", "abwesend", "aktiv", "Aktivierungswort",
    "AKUDIKOs", "Alarm", "alle", "alles", "als", "am", "an", "andere", "anderer", "anders", "Anfrage", "angehalten",
    "angelernt", "angezeigt", "Anker", "anlernen", "Anruf", "Ansage", "antippen", "Antwort", "Anzeige", "anzeigen", "Arbeit",
    "Artikel", "Assist", "Assistant", "auf", "Aufgabe", "Aufgaben", "Aufgabenliste", "Aufnahme", "Aufnahmen", "aus",
    "ausgeblendet", "ausgeschaltet", "Aussprache", "auswählen", "Auto", "Autorisierung", "Beacon", "beenden", "beendet",
    "beide", "belegt", "berechtigt", "Bereich", "bereit", "besetzt", "besser", "Bestand", "bestätigen", "bestätigt",
    "Bestätigung", "Betriebsart", "bewölkt", "Bild", "bis", "Bitte", "Bluetooth", "Boost", "Browser", "Clip", "Code",
    "Computer", "danach", "Daten", "dB", "dBm", "Deck", "dem", "den", "Design", "Deutsch", "Di", "Dienstag", "dimmbar", "Do",
    "Donnerstag", "Dosierung", "dunkel", "duschen", "Eco", "eigenes", "eingerichtet", "Einheit", "einmalig", "einzeln",
    "Empfang", "Empfindlichkeit", "Ende", "Englisch", "entfernt", "erforderlich", "ergänzen", "Erinnerung", "erkannt",
    "erledigt", "erreichbar", "erreicht", "erst", "es", "ESPHome", "extrem", "falsch", "Farbe", "Fehler", "fehlt", "fertig",
    "Filtertest", "Firmware", "folgt", "Fr", "freigeben", "freigegeben", "Freitag", "Frost", "Funk", "fällig", "Füllstand",
    "für", "ganztägig", "Geh", "gehört", "gekoppelt", "geladen", "Gelb", "gelernt", "gemerkt", "geplant", "gerade", "gereinigt",
    "gering", "Gerät", "Geräte", "Geräusch", "gesendet", "gespeichert", "gesperrt", "gestoppt", "gestört", "Gewicht",
    "Gewitter", "gewählt", "gleich", "Green", "Grenze", "groß", "Grundriss", "Gruppe", "h", "Hagel", "halten", "Hausalarm",
    "Haustür", "hell", "Helligkeit", "heute", "Hey", "hier", "Home", "höre", "hören", "hört", "ich", "in", "Integr",
    "Integrationen", "iPhone", "Ja", "jetzt", "Kalender", "Kalenderfehler", "Kamera", "kann", "Karte", "kein", "keine",
    "keinen", "kg", "Klang", "klare", "Klingel", "klingeln", "klingelt", "knapp", "Komfort", "kommt", "koppeln", "Körperfett",
    "lade", "laden", "Lagerorte", "lang", "laut", "lauter", "Lautsprecher", "leicht", "leise", "leiser", "lernen", "Lernplan",
    "Licht", "Liste", "Live", "läuft", "löschen", "m", "Mach", "mal", "Man", "manuell", "max", "mehr", "Melodie", "Menü",
    "Meter", "Mi", "Mikrofon", "Mikrofontest", "min", "Minuten", "mit", "mittel", "Mittwoch", "ml", "mm", "Mo", "Mode", "Modus",
    "Moment", "Montag", "Morgen", "Musik", "Muster", "möglich", "nach", "nachbestellen", "Nachricht", "Nacht", "nah", "Nebel",
    "Nein", "Netzwerk", "neu", "neuer", "nicht", "nichts", "Night", "nochmal", "Normal", "nur", "Nächste", "nächstes", "oder",
    "offen", "offline", "oft", "ohne", "online", "Ort", "Ortung", "passt", "Pause", "pausiert", "Peak", "Person", "Plan",
    "privat", "Privatquartier", "Probe", "prüfen", "Puls", "Radio", "Rang", "Rauch", "Raum", "Raumklima", "Rauschfilter",
    "Reduktion", "Regen", "registriere", "registriert", "reinigen", "Ring", "Rollo", "Rot", "rufe", "s", "Sa", "sagen",
    "Samstag", "Scan", "schaltbar", "Schlaf", "schließt", "Schlüssel", "Schnee", "Schneeregen", "schon", "Schritte", "Schwelle",
    "schwer", "Screens", "Sender", "Setup", "setzen", "sicher", "So", "soll", "Sollwert", "sonnig", "Sonntag", "Speicher",
    "Sprachassistent", "Sprachausgabe", "Sprachdienst", "Spracherkennung", "sprechen", "sprich", "spricht", "Starkregen",
    "Start", "Std", "Stopp", "Stufe", "stumm", "Stunden", "suche", "System", "Systemalarm", "Szene", "Sätze", "Tag", "Tage",
    "teils", "Temperatur", "Termin", "Termine", "Test", "testen", "Thermostat", "Tiefschlaf", "tippen", "Ton", "täglich", "Uhr",
    "um", "unbekannt", "ungenau", "Unwetter", "Urlaub", "Verarbeitung", "verbinde", "Verbindung", "verbleibend", "verbunden",
    "vergeben", "Vergleich", "Verlauf", "verloren", "Version", "verstanden", "verteilt", "Verwaltung", "verzerren", "viele",
    "Vierkreis", "voll", "Vollbild", "von", "vor", "vorbei", "Voreinstellung", "vorgemerkt", "Vorrat", "Vorschau", "war",
    "Warmwasser", "Warnung", "Warnungen", "warte", "warten", "wartet", "Waschgänge", "Wecker", "weg", "weiter", "weitere",
    "wem", "wenige", "Werte", "Wetter", "Wiedergabe", "windig", "wird", "Woche", "Wochentage", "Wolken", "wählen", "zeigen",
    "Zeit", "ziehen", "Ziel", "zu", "Zugang", "zuhause", "zuletzt", "zur", "zurück", "ähnlich", "ändern", "öffnen", "über",
    "Übertragung",
};

// Next letter in capitals; "ß" counts as "SS". Works for ASCII and the German umlauts (UTF-8).
class Capitals {
 public:
  explicit Capitals(const char *text) : at_(text) {}
  uint8_t next() {
    if (second_s_) return second_s_ = false, 'S';
    const uint8_t c = uint8_t(*at_);
    if (!c) return 0;
    const bool after_umlaut_mark = umlaut_;
    umlaut_ = c == 0xC3;
    ++at_;
    if (umlaut_ && uint8_t(*at_) == 0x9F) {
      ++at_;
      umlaut_ = false;
      second_s_ = true;
      return 'S';
    }
    if (after_umlaut_mark) return c >= 0xA0 ? c - 0x20 : c;
    return c >= 'a' && c <= 'z' ? c - 0x20 : c;
  }

 private:
  const char *at_;
  bool umlaut_{false}, second_s_{false};
};
inline int compare(const char *a, const char *b) {
  Capitals left(a), right(b);
  while (true) {
    const uint8_t x = left.next(), y = right.next();
    if (x != y || !x) return int(x) - int(y);
  }
}
// Normal spelling of a word in capitals, or nullptr.
inline const char *find(const char *word) {
  int low = 0, high = int(sizeof(words) / sizeof(words[0])) - 1;
  while (low <= high) {
    const int middle = (low + high) / 2, order = compare(word, words[middle]);
    if (order == 0) return words[middle];
    if (order < 0) high = middle - 1;
    else low = middle + 1;
  }
  return nullptr;
}

inline bool capital_at(const std::string &text, size_t i) {
  const uint8_t c = uint8_t(text[i]);
  return (c >= 'A' && c <= 'Z') || c == 0xC3 || (i > 0 && uint8_t(text[i - 1]) == 0xC3 && c < 0xA0);
}
inline bool letter_at(const std::string &text, size_t i) {
  const uint8_t c = uint8_t(text[i]);
  return c == 0xC3 || (i > 0 && uint8_t(text[i - 1]) == 0xC3) || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z');
}

inline bool unit(const char *word) {
  for (const char *unit : {"dB", "dBm", "kg", "m", "max", "min", "ml", "mm", "s"})
    if (std::strcmp(word, unit) == 0) return true;
  return false;
}
inline std::string begin_with_capital(std::string word) {
  if (word[0] >= 'a' && word[0] <= 'z') word[0] = char(word[0] - 0x20);
  else if (word.size() > 1 && uint8_t(word[0]) == 0xC3 && uint8_t(word[1]) >= 0xA0) word[1] = char(uint8_t(word[1]) - 0x20);
  return word;
}

inline std::string normal(const std::string &text) {
  std::string result;
  for (size_t i = 0; i < text.size();) {
    if (!letter_at(text, i)) {
      result += text[i++];
      continue;
    }
    size_t end = i;
    bool capitals = true;
    for (; end < text.size() && letter_at(text, end); ++end) capitals &= capital_at(text, end);
    const std::string word = text.substr(i, end - i);
    const char *known = capitals ? find(word.c_str()) : nullptr;
    const size_t before = result.find_last_not_of(' ');
    const bool begins = before == std::string::npos;
    // A unit follows a number or stands alone; otherwise a single letter is an initial.
    if (known && unit(known)) {
      const bool counts = begins ? end == text.size() : result[before] == '-' || (result[before] >= '0' && result[before] <= '9');
      result += counts ? std::string(known) : word;
    } else {
      result += !known ? word : begins && std::strcmp(known, "iPhone") != 0 ? begin_with_capital(known) : std::string(known);
    }
    i = end;
  }
  return result;
}
}  // namespace akudiko_spelling
