#pragma once
#include <cstdint>
#include "esphome/components/display/display.h"
#include "lcars.h"

// Night mode: the usual LCARS layout in dark reds on black. The frame colours
// are exchanged, everything else is turned into red while it is drawn.
namespace akudiko_night {
using esphome::Color;

constexpr int level = 68;  // brightness of the reds in percent

// Red share of a colour. Colours of the night palette are already red.
inline uint8_t red_of(uint8_t r, uint8_t g, uint8_t b) {
  const int red = g > 25 || b > 25 ? (r * 3 + g * 5 + b * 2) / 10 : r;
  return static_cast<uint8_t>(red * level / 100);
}

// Exchanges the colours of the frames. Called before each frame is drawn.
inline void use(bool night) {
  using namespace akudiko_lcars;
  white = night ? Color(255, 20, 0) : Color(255, 255, 255);
  offline = night ? Color(255, 20, 0) : Color(255, 85, 68);
  inactive = night ? Color(55, 0, 0) : Color(110, 100, 130);
  orange = night ? Color(180, 0, 0) : Color(255, 153, 102);
  purple = night ? Color(110, 0, 0) : Color(204, 153, 204);
  blue = night ? Color(145, 0, 0) : Color(153, 153, 255);
  peach = night ? Color(85, 0, 0) : Color(255, 204, 153);
  const Color bright(255, 25, 0), medium(195, 0, 0);
  clock_minutes = night ? bright : blue;
  standard_palette = night ? Palette{orange, purple, blue, peach, medium, bright, medium, medium, medium, Color(55, 0, 0)}
                           : Palette{orange, purple, blue, peach, purple, peach, orange, blue, peach, Color(61, 51, 80)};
}

// Passes every pixel on to the real display as a shade of red.
class Display : public esphome::display::Display {
 public:
  explicit Display(esphome::display::Display &screen) : screen_(screen) {}
  void draw_pixel_at(int x, int y, Color color) override {
    if (!this->get_clipping().inside(x, y)) return;
    screen_.draw_pixel_at(x, y, Color(red_of(color.r, color.g, color.b), 0, 0));
  }
  void update() override {}
  esphome::display::DisplayType get_display_type() override { return screen_.get_display_type(); }

 protected:
  int get_width_internal() override { return screen_.get_width(); }
  int get_height_internal() override { return screen_.get_height(); }
  esphome::display::Display &screen_;
};

}  // namespace akudiko_night
