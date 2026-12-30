#pragma once
#include "doorbell.h"
#include "screens.h"

// Page "Klingel anlernen" of the settings, and the view when somebody rings. Only drawing.
namespace akudiko_screens {
class DoorbellScreen : public Screen {
 public:
  using Screen::Screen;

  void draw(const akudiko_doorbell::Session &session, const akudiko_doorbell::Hearing *hearing) {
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
        segment_labels("BILD", learnt ? "NEU" : "START");
        heading("HAUSTÜR");
        words(paused ? "PAUSIERT" : learnt ? "GELERNT" : "NICHT GELERNT");
        return hint(paused ? "ZU OFT ERKANNT" : format("%d MAL KLINGELN", needed));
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
    heading("KLINGEL");
    words("ES KLINGELT");
    draw_bar(it_, *color_, camera ? int(s_.now_ms / 500 % 10) + 1 : 10);
    hint(state);
  }
  // Whether a tap at this height closes the view: below the whole picture is "OK".
  static bool closes(const akudiko_doorbell::Visitor &visitor, int y) {
    return visitor.whole() && y >= (size + visitor.height()) / 2;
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
      const int left = (size - width(font_.label, "OK") - 18) / 2;
      disc(left + 7, bottom + 20, 7, color_->value);
      return text(left + 18, bottom + 25, font_.label, color_->value, TextAlign::BASELINE_LEFT, "OK");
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
    text(lower - 4, bottom + 32, font_.label, ground, TextAlign::BASELINE_RIGHT, "LIVE", color_->secondary);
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
    const Box key{90, bottom + 17, 60, 21};
    akudiko_smooth::box(it_, key.x, key.y, key.width, key.height, 10, color_->primary, ground);
    text(size / 2, key.y + (key.height + font_.label->get_capheight()) / 2, font_.label, ground, TextAlign::BASELINE_CENTER, "OK",
         color_->primary);
  }
  void hint(const std::string &value) {
    text(left, 184, font_.label, color_->detail, TextAlign::BASELINE_LEFT, value);
  }
};
}  // namespace akudiko_screens
