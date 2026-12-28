#pragma once
#include <algorithm>
#include <cmath>
#include "smooth.h"

// Phasers and torpedoes of the battle: white in the middle, glowing out into the color of their owner.
namespace akudiko_weapons {
using esphome::Color;
using esphome::display::Display;

inline const Color white{255, 255, 255}, our_phaser{255, 128, 0}, our_torpedo{255, 0, 0};
// Every people has its own color; orange and red are ours. See battle_peoples.py.
inline Color color_of(int people) {
  static const Color colors[] = {{255, 225, 0},  {40, 235, 70},  {0, 225, 215},   {70, 130, 255},
                                 {255, 95, 185}, {165, 80, 255}, {215, 235, 255}, {190, 255, 60}};
  return colors[people & 7];
}
// "heat" 0: the edge of the glow, 1: the pure color, 2: white
inline Color glowing(Color tone, float heat) {
  const Color edge(tone.r / 6, tone.g / 6, tone.b / 6);
  return heat < 1 ? akudiko_smooth::mix(tone, edge, std::max(0.0f, heat)) : akudiko_smooth::mix(white, tone, std::min(1.0f, heat - 1));
}

// A beam that becomes narrow in the distance; the widths are those of its core.
inline void beam(Display &it, float x1, float y1, float width1, float x2, float y2, float width2, Color tone) {
  constexpr float glow = 2.3f;
  const float dx = x2 - x1, dy = y2 - y1, square = std::max(0.01f, dx * dx + dy * dy), reach = std::max(width1, width2) * glow + 1;
  const int left = std::max(0, int(std::min(x1, x2) - reach)), right = std::min(it.get_width() - 1, int(std::max(x1, x2) + reach));
  const int top = std::max(0, int(std::min(y1, y2) - reach)), bottom = std::min(it.get_height() - 1, int(std::max(y1, y2) + reach));
  for (int y = top; y <= bottom; ++y)
    for (int x = left; x <= right; ++x) {
      const float along = std::max(0.0f, std::min(1.0f, ((x - x1) * dx + (y - y1) * dy) / square));
      const float far = std::hypot(x - x1 - along * dx, y - y1 - along * dy) / (width1 + (width2 - width1) * along);
      if (far > glow) continue;
      const float fade = (glow - far) / (glow - 1);
      it.draw_pixel_at(x, y, glowing(tone, far > 1 ? fade * fade : 1 + (1 - far) / 0.6f));
    }
}

// A hit: a glowing point with splinters, on the way outwards from 0 to 1.
inline void impact(Display &it, float x, float y, float size, Color tone, float share, Color back) {
  for (int i = 0; i < 8; ++i) {
    const float a = i * float(M_PI) / 4 + 0.35f, far = size * (i % 2 ? 1.6f : 2.4f) * (0.6f + share);
    akudiko_smooth::line(it, x + size * std::sin(a), y + size * std::cos(a), x + far * std::sin(a), y + far * std::cos(a), 1.6f, tone, back);
  }
  const float core = size * 0.62f * (1 - 0.4f * share);
  beam(it, x - 0.5f, y, core, x + 0.5f, y, core, tone);
}

// A torpedo with eight rays, long and short ones by turns.
inline void torpedo(Display &it, float x, float y, float size, float turn, Color tone) {
  constexpr float longest = 2.3f, step = float(M_PI) / 4;
  const int reach = int(size * longest) + 2, cx = int(std::lround(x)), cy = int(std::lround(y));
  for (int py = std::max(0, cy - reach); py <= std::min(it.get_height() - 1, cy + reach); ++py)
    for (int px = std::max(0, cx - reach); px <= std::min(it.get_width() - 1, cx + reach); ++px) {
      const float dx = px - x, dy = py - y, far = std::hypot(dx, dy) / size;
      if (far > longest) continue;
      float light = 0.75f * std::exp(-far * far) + 0.75f * std::exp(-9 * far * far);
      const float a = std::atan2(dy, dx) + turn, ray = std::round(a / step), aside = std::fabs(std::sin(a - ray * step)) * far * size;
      light += 0.55f * std::max(0.0f, 1 - aside / 1.3f) * std::max(0.0f, 1 - far / (int(ray) & 1 ? 1.5f : longest));
      if (light >= 0.22f) it.draw_pixel_at(px, py, glowing(tone, light < 0.72f ? 0.45f + 0.55f * light / 0.72f : 1 + (light - 0.72f) / 0.53f));
    }
}
}  // namespace akudiko_weapons
