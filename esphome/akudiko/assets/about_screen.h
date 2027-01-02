#pragma once
#include "esphome/components/image/image.h"
#include "screens.h"

// About page: DODENA symbol, versions of device and integration, and lettering. Only drawing.
namespace akudiko_screens {
class AboutScreen : public Screen {
 public:
  AboutScreen(Display &it, const Fonts &fonts, const State &state, esphome::image::Image *lettering)
      : Screen(it, fonts, state), lettering_(lettering) {}

  // "integration" is empty until Home Assistant has named it.
  void draw(const char *firmware, const std::string &integration, const char *esphome_version) {
    frame(standard_palette, "ÜBER", clock(), "SYSTEM");
    segment_labels("MEHR", "MENÜ");
    heading("VERSION");
    symbol(84, 103);
    version(92, "AKUDIKO", firmware);
    version(116, "INTEGR.", integration.empty() || !s_.online ? "--" : integration);
    if (reduced) {
      text(left, 158, font_.title, color_->value, TextAlign::BASELINE_LEFT, "DODENA");
    } else {
      lettering();
    }
    text(left, 184, font_.label, color_->detail, TextAlign::BASELINE_LEFT, std::string("ESPHOME ") + esphome_version);
  }

 private:
  void version(int y, const char *name, const std::string &value) {
    text(113, y, font_.label, color_->detail, TextAlign::BASELINE_LEFT, name);
    text(reduced ? 214 : right + 4, y, reduced ? font_.label : font_.value, color_->value, TextAlign::BASELINE_RIGHT, value);
  }
  // The image starts with a small copy of the symbol; show only its letters.
  void lettering() {
    constexpr int symbol_width = 26, top = 136;
    it_.start_clipping(left, top, size, top + lettering_->get_height());
    it_.image(left - symbol_width, top, lettering_);
    it_.end_clipping();
  }
  // Four circles, the lower one filled.
  void symbol(int x, int y) {
    constexpr int distance = 15, radius = 9;
    const Color red(230, 0, 18);
    const auto ring = [&](int cx, int cy) {
      if (reduced) return akudiko_smooth::ring(it_, cx, cy, radius - 1, 2, red, ground);
      it_.circle(cx, cy, radius, red);
      it_.circle(cx, cy, radius - 1, red);
    };
    ring(x, y - distance);
    ring(x - distance, y);
    ring(x + distance, y);
    ring(x, y + distance);
    if (reduced) disc(x, y + distance, radius - 4, red);
    else it_.filled_circle(x, y + distance, radius - 4, red);
  }

  esphome::image::Image *lettering_;
};
}  // namespace akudiko_screens
