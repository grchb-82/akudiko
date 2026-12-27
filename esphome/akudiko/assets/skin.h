#pragma once
#include <cstdint>
#include "lcars.h"
#include "night.h"

// Appearance of the views: LCARS, or without a frame ("Reduktion") on a light or a dark ground.
// Without a frame one colour marks what applies at the moment, everything else is ink or grey.
namespace akudiko_skin {
using esphome::Color;
enum class Skin { lcars, light, dark };  // in the order of the setting

struct Colours {
  Color ground, ink, muted, middle, field, signal;
};
inline const Colours light{Color(233, 232, 227), Color(30, 31, 31), Color(92, 93, 89),
                           Color(110, 109, 103), Color(203, 202, 195), Color(191, 66, 10)};
inline const Colours dark{Color(27, 28, 30), Color(236, 235, 230), Color(169, 168, 161),
                          Color(150, 149, 143), Color(74, 75, 79), Color(255, 122, 51)};
// Night mode draws shades of red only, see night.h.
inline const Colours night{Color(0, 0, 0), Color(255, 20, 0), Color(190, 0, 0),
                           Color(150, 0, 0), Color(85, 0, 0), Color(255, 25, 0)};
// Alerts fill the whole view, and warnings outside night mode.
inline const Colours yellow{Color(242, 194, 48), Color(30, 31, 31), Color(70, 60, 25),
                            Color(110, 88, 20), Color(201, 156, 20), Color(30, 31, 31)};
inline const Colours red{Color(196, 22, 28), Color(255, 255, 255), Color(255, 220, 218),
                         Color(255, 190, 186), Color(228, 96, 98), Color(255, 255, 255)};

inline bool is_night{false};

// Gives the colours of the frames, which all views use, their meaning without a frame.
inline void fill_with(const Colours &c) {
  using namespace akudiko_lcars;
  ground = c.ground;
  white = c.ink;
  offline = signal_color = orange = c.signal;
  inactive = peach = c.field;
  purple = c.middle;
  blue = c.muted;
  standard_palette = Palette{c.ink, c.middle, c.muted, c.field, c.muted, c.ink, c.muted, c.muted, c.ink, c.field};
}

// Called before each view is drawn.
inline void use(Skin skin, bool at_night) {
  akudiko_night::use(at_night);
  is_night = at_night;
  akudiko_lcars::reduced = skin != Skin::lcars;
  if (akudiko_lcars::reduced) fill_with(at_night ? night : skin == Skin::light ? light : dark);
}
}  // namespace akudiko_skin
