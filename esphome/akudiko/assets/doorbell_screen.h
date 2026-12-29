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
          phase == Phase::listen ? "ABBRUCH" : phase == Phase::finished ? "FERTIG" : "ZURÜCK");
    switch (phase) {
      case Phase::listen:
        heading("KLINGELN", format("%d/%d", session.found(), needed));
        words(session.found() == 0 ? "BITTE KLINGELN" : "NOCHMAL");
        draw_bar(it_, *color_, session.found(), needed);
        return hint(!session.heard() ? "ICH HÖRE ZU" : session.matched() ? "GEHÖRT" : "KLANG WAR ANDERS");
      case Phase::finished:
        heading("HAUSTÜR", format("%d/%d", needed, needed));
        words("GELERNT");
        draw_bar(it_, *color_, 10);
        return hint("ZUR PROBE KLINGELN");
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
  // The label lies on the picture of the camera.
  void picture_label() {
    if (ringed) akudiko_ring::arc(it_, 0, 360, signal_color, signal_color, akudiko_ring::path, 10);
    const Box box{78, ringed ? 188 : 206, 84, 22};
    akudiko_smooth::box(it_, box.x, box.y, box.width, box.height, 11, ground, ground);
    text(box.x + box.width / 2, box.y + (box.height + font_.label->get_capheight()) / 2, font_.label,
         reduced ? white : color_->primary, TextAlign::BASELINE_CENTER, "HAUSTÜR");
  }

 private:
  void hint(const std::string &value) {
    text(left, 184, font_.label, color_->detail, TextAlign::BASELINE_LEFT, value);
  }
};
}  // namespace akudiko_screens
