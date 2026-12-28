#pragma once
#include "camera.h"
#include "screens.h"

// Page "Kamera". Only drawing.
namespace akudiko_screens {
// Place of the picture within the frame of the present design.
inline Box camera_box() {
  return reduced ? Box{56, 54, 160, 134} : twin_angles ? Box{52, 75, 188, 114} : Box{50, 50, 190, 140};
}

class CameraScreen : public Screen {
 public:
  using Screen::Screen;

  void draw(akudiko_camera::Page &page) {
    using akudiko_camera::Phase;
    if (page.full()) return whole(page);
    const Phase phase = page.phase();
    const char *states[] = {"WARTE", "WARTE", "LIVE", "PAUSE", "FEHLER", "KEINE"};
    const char *actions[] = {"", "", reduced ? "GROSS" : "VOLLBILD", "WEITER", "NOCHMAL", ""};
    const bool several = page.count() > 1;
    // The header with two angles shortens the name itself.
    const std::string name = upper(page.name()), title = twin_angles ? name : cut(font_.label, name, 95);
    frame(phase == Phase::missing ? red_palette : standard_palette, title, clock(), actions[int(phase)],
          reduced ? "" : states[int(phase)]);
    if (reduced) state(states[int(phase)], phase == Phase::live);
    segment_labels(several ? format("%d/%d", page.index() + 1, page.count()).c_str() : "", several ? "NÄCHSTE" : "");
    if (page.picture()) return picture(page);
    // With two angles the header keeps the name of the camera.
    if (!twin_angles) heading("KAMERA");
    switch (phase) {
      case Phase::paused:
        words("ANGEHALTEN");
        draw_bar(it_, *color_, 0);
        return hint("NACH 2 MINUTEN");
      case Phase::missing:
        words("KEIN BILD");
        return hint("NICHT ERREICHBAR");
      case Phase::none:
        words("AUSWÄHLEN");
        return hint("IN HOME ASSISTANT");
      default:
        words("BILD KOMMT");
        draw_bar(it_, *color_, int(s_.now_ms / 500 % 10) + 1);
        return hint("VERBINDE");
    }
  }

 private:
  void hint(const std::string &value) {
    text(left, 184, font_.label, color_->detail, TextAlign::BASELINE_LEFT, value);
  }
  void state(const char *name, bool live) {
    if (live) disc(20, 101, 3, signal_color);
    text(live ? 38 : 32, 106, font_.label, live ? color_->value : color_->detail, TextAlign::BASELINE_CENTER, name);
  }
  void pixels(int x, int y, akudiko_camera::Page &page) {
    it_.draw_pixels_at(x, y, page.size().width, page.size().height, page.picture(), esphome::display::COLOR_BITNESS_565, true);
  }
  void whole(akudiko_camera::Page &page) {
    constexpr int height = 22;
    pixels(0, 0, page);
    const std::string name = cut(font_.label, upper(page.name()), 90);
    const int wide = std::max(84, width(font_.label, name) + 24);
    const Box box{(size - wide) / 2, 206, wide, height};
    akudiko_smooth::box(it_, box.x, box.y, box.width, box.height, height / 2, ground, ground);
    text(size / 2, box.y + (box.height + font_.label->get_capheight()) / 2, font_.label,
         reduced ? white : color_->primary, TextAlign::BASELINE_CENTER, name);
  }
  // Round corners, where the display does not cut the picture off anyway.
  void picture(akudiko_camera::Page &page) {
    const Box box = camera_box();
    // A picture for the design before the last change does not fit.
    if (page.size().width != box.width || page.size().height != box.height) return;
    pixels(box.x, box.y, page);
    const int radius = reduced ? 14 : twin_angles ? 10 : 16;
    const uint8_t *data = page.picture();
    for (const bool lower : {false, true})
      for (const bool on_right : {false, true})
        for (int j = 0; j < radius && (reduced || !on_right); ++j)
          for (int i = 0; i < radius; ++i) {
            const float share = std::hypot(radius - i - 0.5f, radius - j - 0.5f) - radius + 0.5f;
            if (share <= 0) continue;
            const int x = on_right ? box.width - 1 - i : i, y = lower ? box.height - 1 - j : j;
            const uint8_t *pixel = data + (y * box.width + x) * 2;
            const Color color(pixel[0] & 0xF8, uint8_t(pixel[0] << 5 | (pixel[1] >> 3 & 0x1C)), uint8_t(pixel[1] << 3));
            it_.draw_pixel_at(box.x + x, box.y + y, akudiko_smooth::mix(ground, color, std::min(1.0f, share)));
          }
  }
};
}  // namespace akudiko_screens
