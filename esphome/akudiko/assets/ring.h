#pragma once
#include "lcars.h"
#include "smooth.h"

// Shapes and touch fields of the designs "Vierkreis hell" and "Vierkreis dunkel": a ring at the edge of the
// display carries a value, for example the minutes, and four circles are the sign of AKUDIKO.
namespace akudiko_ring {
using akudiko_lcars::Box;
using esphome::Color;
using esphome::display::Display;

constexpr float centre = 119.5f;
constexpr float inside = 106;              // radius of the field for the contents
constexpr float path = 113, width = 6;     // the value on the ring
constexpr float narrow = 117.5f;              // views with many details have a narrow ring only

// Colours outside of the contents, see skin.h.
struct Colours { Color face, track, mark; };
inline Colours colours{Color(10, 10, 10), Color(51, 51, 51), Color(255, 255, 255)};

// Fields of the pages whose buttons differ from the other designs without a frame.
constexpr Box foot{0, 186, 180, 54};       // the only button below the contents
struct AlarmFields { Box hours, minutes, next, mode, days, toggle, minus, plus; };
inline const AlarmFields &alarm_fields() {
  using namespace akudiko_lcars;
  static constexpr AlarmFields usual{hours_field, minutes_field, next_button, mode_button, days_button, action_button,
                                     minus_button, plus_button};
  // Swiping over the time replaces the two buttons for five minutes.
  static constexpr AlarmFields ring{{36, 66, 82, 70}, {118, 66, 86, 70}, {50, 24, 140, 40}, {40, 168, 54, 44},
                                    {30, 138, 180, 28}, {94, 168, 90, 50}, {0, 0, 0, 0}, {0, 0, 0, 0}};
  return akudiko_lcars::ringed ? ring : usual;
}

// Point on a circle; the angle counts clockwise from the top.
inline float across(float degrees, float radius = path) { return centre + radius * std::sin(degrees * 0.0174533f); }
inline float down(float degrees, float radius = path) { return centre - radius * std::cos(degrees * 0.0174533f); }

// Filled circle in the middle of the display, much faster than akudiko_smooth::disc.
inline void plate(Display &it, float radius, Color color, Color back) {
  for (int y = int(centre - radius); y <= int(centre + radius + 1); ++y) {
    const float height = std::fabs(y - centre), half = radius > height ? std::sqrt(radius * radius - height * height) : 0;
    const int whole = std::max(0, int(half) - 2);
    if (whole) it.filled_rectangle(int(centre + 0.5f) - whole, y, 2 * whole, 1, color);
    for (int x = whole; x <= int(half) + 14 && x < 120; ++x) {
      const float share = radius - std::hypot(x + 0.5f, height) + 0.5f;
      if (share <= 0) break;
      const Color shade = share >= 1 ? color : akudiko_smooth::mix(color, back, share);
      it.draw_pixel_at(120 + x, y, shade);
      it.draw_pixel_at(119 - x, y, shade);
    }
  }
}

// Part of a circle with round ends, or the whole circle. Only the pixels near the line are looked at.
inline void arc(Display &it, float start, float sweep, Color color, Color back, float radius = path, float width = akudiko_ring::width) {
  if (sweep <= 0) return;
  const bool whole = sweep >= 359.5f;
  const float half = width / 2, outer = radius + half + 1, inner = radius - half - 1, middle = (start + sweep / 2) * 0.0174533f;
  const float towards_x = std::sin(middle), towards_y = -std::cos(middle), limit = std::cos(sweep / 2 * 0.0174533f);
  const float ends[2][2] = {{across(start, radius), down(start, radius)}, {across(start + sweep, radius), down(start + sweep, radius)}};
  const auto draw = [&](int from, int to, int y) {
    for (int x = std::max(0, from); x <= std::min(akudiko_lcars::size - 1, to); ++x) {
      const float dx = x - centre, dy = y - centre, distance = std::sqrt(dx * dx + dy * dy);
      float apart = std::fabs(distance - radius);
      if (!whole && dx * towards_x + dy * towards_y < limit * distance)
        apart = std::min(std::hypot(x - ends[0][0], y - ends[0][1]), std::hypot(x - ends[1][0], y - ends[1][1]));
      const float share = half - apart + 0.5f;
      if (share > 0) it.draw_pixel_at(x, y, share >= 1 ? color : akudiko_smooth::mix(color, back, share));
    }
  };
  for (int y = 0; y < akudiko_lcars::size; ++y) {
    const float height = std::fabs(y - centre);
    if (height > outer) continue;
    const int far = int(std::sqrt(outer * outer - height * height)) + 1;
    const int near = height < inner ? int(std::sqrt(inner * inner - height * height)) : 0;
    if (!near) {
      draw(int(centre) - far, int(centre) + 1 + far, y);
      continue;
    }
    draw(int(centre) - far, int(centre) + 1 - near, y);
    draw(int(centre) + near, int(centre) + 1 + far, y);
  }
}
inline void value(Display &it, float start, float sweep, Color color) { arc(it, start, sweep, color, colours.face); }
inline void knob(Display &it, float degrees, Color color, float radius = 5) {
  akudiko_smooth::disc(it, across(degrees), down(degrees), radius, color, colours.face);
}

// Ground of a main view: the field for the contents and the dark ring, with a track if it carries a value.
inline void backdrop(Display &it, bool track = true) {
  it.fill(colours.face);
  if (track) arc(it, 0, 360, colours.track, colours.face, path, 4);
  plate(it, inside, akudiko_lcars::ground, colours.face);
}
// Ring of all other views. The red part shows the place of the page among all pages.
inline void narrow_ring(Display &it, int place, Color color) {
  arc(it, 0, 360, colours.track, akudiko_lcars::ground, narrow, 6);
  if (place >= 0) arc(it, place * 360.0f / akudiko_lcars::pages, 360.0f / akudiko_lcars::pages, color, colours.track, narrow, 6);
}

// The four circles; "lit" tells which of them are filled: 1 top, 2 right, 4 bottom, 8 left.
inline void sign(Display &it, float x, float y, float size, int lit, Color color) {
  struct Circle { float x, y, radius, core; };
  static constexpr Circle circles[] = {{0, -135, 70, 41}, {128, -4, 70, 41}, {0, 136, 82, 54}, {-128, -4, 70, 41}};
  const float scale = size / 455;
  for (int i = 0; i < 4; ++i) {
    const auto &circle = circles[i];
    const float cx = x + circle.x * scale, cy = y + circle.y * scale;
    akudiko_smooth::ring(it, cx, cy, circle.radius * scale, std::max(1.6f, 21 * scale), color, akudiko_lcars::ground);
    if (lit & (1 << i)) akudiko_smooth::disc(it, cx, cy, circle.core * scale, color, akudiko_lcars::ground);
  }
}
}  // namespace akudiko_ring
