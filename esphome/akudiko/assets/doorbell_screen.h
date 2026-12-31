#pragma once
#include "doorbell.h"
#include "screens.h"

// Page "Klingel anlernen" of the settings, and the view when somebody rings. Only drawing.
namespace akudiko_screens {
class DoorbellScreen : public Screen {
 public:
  using Screen::Screen;

  // "listens": whether the options of the integration want this device to listen for the doorbell.
  void draw(const akudiko_doorbell::Session &session, const akudiko_doorbell::Hearing *hearing, bool listens) {
    using akudiko_doorbell::Part;
    using akudiko_doorbell::Phase;
    constexpr int needed = akudiko_doorbell::Learner::needed;
    const bool learnt = hearing && hearing->listener.ready(), paused = learnt && hearing->listener.paused();
    const Phase phase = session.phase();
    frame(phase == Phase::failed ? red_palette : standard_palette, "KLINGEL", clock(),
          phase == Phase::listen ? "ABBRUCH" : phase == Phase::offer ? "NEIN" : phase == Phase::finished ? "FERTIG" : "ZURÜCK");
    switch (phase) {
      case Phase::listen:
        heading("KLINGELN", format("%d/%d", session.found(), needed));
        words(session.found() == 0 ? "BITTE KLINGELN" : "NOCHMAL");
        draw_bar(it_, *color_, session.found(), needed);
        return hint(!session.heard() ? "ICH HÖRE ZU" : session.matched() ? "GEHÖRT" : "KLANG WAR ANDERS");
      case Phase::offer:
      case Phase::sending:
        if (phase == Phase::offer) segment_labels("HÖREN", "JA");
        heading("AUFNAHME");
        words(phase == Phase::offer ? "NEUER TON?" : "MOMENT");
        draw_bar(it_, *color_, 10);
        return hint(phase == Phase::sending ? "WIRD GESPEICHERT" : session.refused() ? "NICHT GESPEICHERT" : "FÜR ALLE AKUDIKOS");
      case Phase::finished:
        heading("HAUSTÜR", format("%d/%d", needed, needed));
        words("GELERNT");
        draw_bar(it_, *color_, 10);
        return hint(session.stored() ? "TON GESPEICHERT" : "ZUR PROBE KLINGELN");
      case Phase::failed:
        heading("ABGEBROCHEN");
        words(session.problem());
        return hint("NOCHMAL: ZURÜCK");
      default:
        if (hearing != nullptr && session.part() != Part::doorbell)
          return stored(session.part(), hearing->listener.count_mistakes());
        segment_labels("BILD", learnt ? "NEU" : "START");
        heading("HAUSTÜR");
        words(paused ? "PAUSIERT" : learnt ? "GELERNT" : "NICHT GELERNT");
        return hint(paused ? "ZU OFT ERKANNT" : !learnt ? format("%d MAL KLINGELN", needed) : !listens ? "HÖRT NICHT ZU"
                    : hearing->memory.has_own() ? "EIGENES MUSTER" : "VERTEILT");
    }
  }

  // Without a picture, or until the first one has arrived.
  void ringing(const akudiko_doorbell::Visitor &visitor) {
    const bool camera = visitor.has_camera();
    const char *state = camera ? "BILD KOMMT" : visitor.without_camera() ? "KEINE KAMERA GEWÄHLT" : "KEIN BILD";
    if (ringed) {
      ring_ground();
      akudiko_ring::value(it_, camera ? int(s_.now_ms / 500 % 6) * 60 : 0, camera ? 120 : 360, signal_color);
      akudiko_ring::sign(it_, size / 2, 88, 90, 15, signal_color);
      centred(160, font_.title, color_->value, "HAUSTÜR");
      return centred(182, font_.label, color_->detail, state);
    }
    frame(standard_palette, "HAUSTÜR", clock(), "OK");
    segment_labels("", "FALSCH");
    heading("KLINGEL");
    words("ES KLINGELT");
    draw_bar(it_, *color_, camera ? int(s_.now_ms / 500 % 10) + 1 : 10);
    hint(state);
  }
  // What came of the word that it was not the doorbell.
  void objection(char answer) {
    frame(standard_palette, "HAUSTÜR", clock(), "OK");
    heading("WAR FALSCH");
    words(answer == 'k' ? "GEMERKT" : answer == 'a' ? "ZU ÄHNLICH" : answer == 'n' ? "NICHTS GEHÖRT" : "MOMENT");
    hint(answer == 'k' ? "KEINE KLINGEL" : answer == 'a' ? "NICHT GEMERKT" : answer == 'n' ? "NICHT GEMERKT" : "WIRD GESPEICHERT");
  }
  enum class Key { none, close, wrong };
  // Below the whole picture, and in the frame without a picture, "FALSCH" is on the left and "OK" on the right.
  static Key key_at(akudiko_doorbell::Visitor &visitor, int x, int y) {
    if (visitor.picture() == nullptr) return !ringed && footer_button.contains(x, y) ? Key::wrong : Key::close;
    if (!visitor.whole() || y < (size + visitor.height()) / 2) return Key::none;
    return x < size / 2 ? Key::wrong : Key::close;
  }
  void picture(akudiko_doorbell::Visitor &visitor) {
    if (visitor.whole()) return whole(visitor);
    pixels(0, 0, size, size, visitor.picture());
    if (ringed) akudiko_ring::arc(it_, 0, 360, signal_color, signal_color, akudiko_ring::path, 10);
    // The label lies on the section.
    const Box box{78, ringed ? 188 : 206, 84, 22};
    akudiko_smooth::box(it_, box.x, box.y, box.width, box.height, 11, ground, ground);
    text(box.x + box.width / 2, box.y + (box.height + font_.label->get_capheight()) / 2, font_.label,
         reduced ? white : color_->primary, TextAlign::BASELINE_CENTER, "HAUSTÜR");
  }

 private:
  void pixels(int x, int y, int width, int height, const uint8_t *data) {
    it_.draw_pixels_at(x, y, width, height, data, esphome::display::COLOR_BITNESS_565, true);
  }
  // The whole picture across the display. What is left above and below names the door and closes the view.
  void whole(akudiko_doorbell::Visitor &visitor) {
    const int top = (size - visitor.height()) / 2, bottom = top + visitor.height();
    color_ = &standard_palette;
    it_.fill(ground);
    pixels((size - visitor.width()) / 2, top, visitor.width(), visitor.height(), visitor.picture());
    if (reduced) {
      if (ringed) akudiko_ring::arc(it_, 0, 360, signal_color, signal_color, akudiko_ring::path, 10);
      text(size / 2, top - 11, font_.value, color_->value, TextAlign::BASELINE_CENTER, "HAUSTÜR");
      const int left = (size - width(font_.label, "FALSCH") - width(font_.label, "OK") - 50) / 2;
      const int right = left + 32 + width(font_.label, "FALSCH");
      disc(left + 7, bottom + 20, 7, color_->detail);
      text(left + 18, bottom + 25, font_.label, color_->detail, TextAlign::BASELINE_LEFT, "FALSCH");
      disc(right + 7, bottom + 20, 7, color_->value);
      return text(right + 18, bottom + 25, font_.label, color_->value, TextAlign::BASELINE_LEFT, "OK");
    }
    if (twin_angles) return twin_bars(top, bottom);
    bars(top, bottom);
  }
  void bar(int x, int end, int y, int height, Color color) { it_.filled_rectangle(x, y, end - x, height, color); }
  void bars(int top, int bottom) {
    // The colours change where both words fit into the round display.
    constexpr int upper = 138, lower = 118;
    bar(0, upper, 0, top - 14, color_->primary);
    bar(upper + gap, size, 0, top - 14, color_->secondary);
    text(upper - 4, top - 18, font_.label, ground, TextAlign::BASELINE_RIGHT, "HAUSTÜR", color_->primary);
    text(upper + gap + 4, top - 18, font_.label, ground, TextAlign::BASELINE_LEFT, clock(), color_->secondary);
    bar(0, 92, top - 11, 6, color_->accent);
    bar(95, upper, top - 11, 6, color_->highlight);
    bar(upper + gap, size, top - 11, 6, color_->primary);
    bar(0, 76, bottom + 5, 6, color_->highlight);
    bar(79, lower, bottom + 5, 6, color_->primary);
    bar(lower + gap, size, bottom + 5, 6, color_->accent);
    bar(0, lower, bottom + 14, size, color_->secondary);
    bar(lower + gap, size, bottom + 14, size, color_->primary);
    text(lower - 4, bottom + 32, font_.label, ground, TextAlign::BASELINE_RIGHT, "FALSCH", color_->secondary);
    text(lower + gap + 4, bottom + 32, font_.label, ground, TextAlign::BASELINE_LEFT, "OK", color_->primary);
  }
  void twin_bars(int top, int bottom) {
    text(140, top - 18, font_.value, color_->label, TextAlign::BASELINE_RIGHT, "HAUSTÜR");
    text(148, top - 18, font_.label, color_->detail, TextAlign::BASELINE_LEFT, clock());
    bar(0, 112, top - 12, 8, color_->primary);
    bar(115, 158, top - 12, 8, color_->highlight);
    bar(161, size, top - 12, 8, color_->secondary);
    bar(0, 62, bottom + 4, 8, color_->secondary);
    bar(65, 140, bottom + 4, 8, color_->accent);
    bar(143, size, bottom + 4, 8, color_->primary);
    twin_foot({54, bottom + 17, 72, 21}, "FALSCH", color_->secondary);
    twin_foot({130, bottom + 17, 50, 21}, "OK", color_->primary);
  }
  void twin_foot(const Box &key, const char *label, Color color) {
    akudiko_smooth::box(it_, key.x, key.y, key.width, key.height, 10, color, ground);
    text(key.x + key.width / 2, key.y + (key.height + font_.label->get_capheight()) / 2, font_.label, ground,
         TextAlign::BASELINE_CENTER, label, color);
  }
  // Views of the own pattern and of the counterexamples, with a key to delete them.
  void stored(akudiko_doorbell::Part part, int mistakes) {
    segment_labels("WEITER", "LÖSCHEN");
    if (part == akudiko_doorbell::Part::own_pattern) {
      heading("HAUSTÜR");
      words("EIGENES MUSTER");
      return hint("HIER ANGELERNT");
    }
    heading("WAR FALSCH");
    words(format("%d GEMERKT", mistakes));
    hint("KEINE KLINGEL");
  }
  void hint(const std::string &value) {
    text(left, 184, font_.label, color_->detail, TextAlign::BASELINE_LEFT, value);
  }
};
}  // namespace akudiko_screens
