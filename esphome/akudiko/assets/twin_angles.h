#pragma once
#include "lcars.h"
#include "smooth.h"

// Frame of the designs "LCARS VOY" and "LCARS LD": one bar enters from above and one from below,
// and both angles meet near the top. The narrow header names the page, the contents get the rest.
// The buttons have the same places as the segments of the other LCARS frame.
namespace akudiko_twin {
using akudiko_lcars::Box;
using akudiko_lcars::Palette;
using esphome::Color;
using esphome::display::Display;

constexpr int left = 60, right = 214;                // text; rows have a dot in front of it
constexpr int column = 46, bar = 8;                  // width of the segments on the left, height of the bars
constexpr int header_left = 66, header_right = 200, header_line = 42;
constexpr int upper_bar = 50, lower_bar = 62;
constexpr Box header{62, 18, 146, 31};               // black part above the bars
constexpr Box accent{0, 91, column, 37};
constexpr Box highlight{0, 131, column, 36};
constexpr Box footer{0, 170, column, akudiko_lcars::size - 170};
constexpr Box first_key{56, 195, 62, 22}, second_key{122, 195, 62, 22};

// Inner corner between column and bar, "down" below the bar, otherwise above it.
inline void inner_corner(Display &it, int x, int y, int radius, bool down, Color color, Color ground) {
  for (int j = 0; j < radius; ++j)
    for (int i = 0; i < radius; ++i) {
      const float share = std::hypot(radius - i - 0.5f, radius - j - 0.5f) - radius + 0.5f;
      if (share > 0)
        it.draw_pixel_at(x + i, down ? y + j : y - 1 - j, akudiko_smooth::mix(color, ground, std::min(1.0f, share)));
    }
}
// Outer corner on the left with this centre: everything beyond the arc becomes black.
inline void outer_corner(Display &it, int cx, int cy, int radius, bool top, Color color, Color ground) {
  for (int j = 0; j <= radius; ++j)
    for (int x = 0; x < cx; ++x) {
      const float share = radius + 0.5f - std::hypot(x + 0.5f - cx, top ? j - 0.5f : j + 0.5f);
      if (share < 1)
        it.draw_pixel_at(x, top ? cy - j : cy + j, akudiko_smooth::mix(color, ground, std::max(0.0f, share)));
    }
}

inline void draw_frame(Display &it, const Palette &color, Color side) {
  using akudiko_lcars::ground, akudiko_lcars::size;
  it.fill(ground);
  // The column comes from above and turns to the right.
  it.filled_rectangle(0, 0, 60, upper_bar + bar, color.primary);
  it.filled_rectangle(60, upper_bar, 88, bar, color.primary);
  inner_corner(it, 60, upper_bar, 10, false, color.primary, ground);
  outer_corner(it, 34, 46, 12, false, color.primary, ground);
  it.filled_rectangle(151, upper_bar, 44, bar, color.highlight);
  it.filled_rectangle(198, upper_bar, size - 198, bar, color.secondary);
  // The column comes from below.
  it.filled_rectangle(0, lower_bar, column, accent.y - 3 - lower_bar, color.secondary);
  it.filled_rectangle(column, lower_bar, 56, bar, color.secondary);
  inner_corner(it, column, lower_bar + bar, 12, true, color.secondary, ground);
  outer_corner(it, 32, 86, 24, true, color.secondary, ground);
  it.filled_rectangle(105, lower_bar, 74, bar, color.accent);
  it.filled_rectangle(182, lower_bar, size - 182, bar, color.primary);
  accent.draw(it, side);
  highlight.draw(it, color.highlight);
  footer.draw(it, color.secondary);
}
}  // namespace akudiko_twin
