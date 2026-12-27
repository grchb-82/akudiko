#pragma once
#include <algorithm>
#include <cmath>
#include "esphome/components/display/display.h"

// Shapes with smooth edges for the views without a frame, see reduction.h. The display
// component draws hard edges only; here the border pixels are mixed with the background.
namespace akudiko_smooth {
using esphome::Color;
using esphome::display::Display;

inline Color mix(Color front, Color back, float share) {
  const auto part = [share](uint8_t a, uint8_t b) { return uint8_t(std::lround(b + (a - b) * share)); };
  return Color(part(front.r, back.r), part(front.g, back.g), part(front.b, back.b));
}

// "distance" tells how far a pixel is outside of the shape; negative values are inside.
template<class Distance>
void shape(Display &it, int left, int top, int right, int bottom, Color color, Color back, const Distance &distance) {
  for (int y = std::max(0, top); y <= std::min(it.get_height() - 1, bottom); ++y)
    for (int x = std::max(0, left); x <= std::min(it.get_width() - 1, right); ++x) {
      const float share = 0.5f - distance(float(x), float(y));
      if (share > 0) it.draw_pixel_at(x, y, share >= 1 ? color : mix(color, back, share));
    }
}

inline void disc(Display &it, float cx, float cy, float radius, Color color, Color back) {
  shape(it, int(cx - radius - 1), int(cy - radius - 1), int(cx + radius + 2), int(cy + radius + 2), color, back,
        [=](float x, float y) { return std::hypot(x - cx, y - cy) - radius; });
}

inline void ring(Display &it, float cx, float cy, float radius, float width, Color color, Color back) {
  const float half = width / 2, outer = radius + half;
  shape(it, int(cx - outer - 1), int(cy - outer - 1), int(cx + outer + 2), int(cy + outer + 2), color, back,
        [=](float x, float y) { return std::fabs(std::hypot(x - cx, y - cy) - radius) - half; });
}

// Line with round ends.
inline void line(Display &it, float x1, float y1, float x2, float y2, float width, Color color, Color back) {
  const float half = width / 2, dx = x2 - x1, dy = y2 - y1, square = std::max(0.01f, dx * dx + dy * dy);
  shape(it, int(std::min(x1, x2) - half - 1), int(std::min(y1, y2) - half - 1), int(std::max(x1, x2) + half + 2),
        int(std::max(y1, y2) + half + 2), color, back, [=](float x, float y) {
          const float along = std::max(0.0f, std::min(1.0f, ((x - x1) * dx + (y - y1) * dy) / square));
          return std::hypot(x - x1 - along * dx, y - y1 - along * dy) - half;
        });
}

// Rectangle with round corners.
inline void box(Display &it, int x, int y, int width, int height, int radius, Color color, Color back) {
  radius = std::min(radius, std::min(width, height) / 2);
  it.filled_rectangle(x + radius, y, width - 2 * radius, height, color);
  it.filled_rectangle(x, y + radius, width, height - 2 * radius, color);
  for (const bool right : {false, true})
    for (const bool lower : {false, true}) {
      const float cx = right ? x + width - radius - 0.5f : x + radius - 0.5f;
      const float cy = lower ? y + height - radius - 0.5f : y + radius - 0.5f;
      const int from_x = right ? x + width - radius : x, from_y = lower ? y + height - radius : y;
      shape(it, from_x, from_y, from_x + radius - 1, from_y + radius - 1, color, back,
            [=](float px, float py) { return std::hypot(px - cx, py - cy) - radius; });
    }
}
}  // namespace akudiko_smooth
