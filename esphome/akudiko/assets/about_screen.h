#pragma once
#include "esphome/components/image/image.h"
#include "screens.h"

// About page: DODENA symbol, firmware version and lettering. Only drawing.
namespace akudiko_screens {
class AboutScreen : public Screen {
 public:
  AboutScreen(Display &it, const Fonts &fonts, const State &state, esphome::image::Image *lettering)
      : Screen(it, fonts, state), lettering_(lettering) {}

  void draw(const char *firmware, const char *esphome_version) {
    frame(standard_palette, "ÜBER", clock(), "SYSTEM");
    segment_labels("", "MENÜ");
    heading("FIRMWARE");
    symbol(84, 103);
    text(118, 113, font_.title, color_->value, TextAlign::BASELINE_LEFT, std::string("V ") + firmware);
    // The image starts with a small copy of the symbol; show only its letters.
    constexpr int symbol_width = 26, top = 136;
    it_.start_clipping(left, top, size, top + lettering_->get_height());
    it_.image(left - symbol_width, top, lettering_);
    it_.end_clipping();
    text(left, 184, font_.label, color_->detail, TextAlign::BASELINE_LEFT, std::string("ESPHOME ") + esphome_version);
  }

 private:
  // Four circles, the lower one filled.
  void symbol(int x, int y) {
    constexpr int distance = 15, radius = 9;
    const Color red(230, 0, 18);
    const auto ring = [&](int cx, int cy) {
      it_.circle(cx, cy, radius, red);
      it_.circle(cx, cy, radius - 1, red);
    };
    ring(x, y - distance);
    ring(x - distance, y);
    ring(x + distance, y);
    ring(x, y + distance);
    it_.filled_circle(x, y + distance, radius - 4, red);
  }

  esphome::image::Image *lettering_;
};
}  // namespace akudiko_screens
