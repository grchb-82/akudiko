#pragma once
#include <cstdint>
#include "lcars.h"
#include "night.h"
#include "ring.h"

// Appearance of the views: LCARS, without a frame ("Reduktion") on a light or a dark ground, or LCARS
// with two angles in the usual colours ("VOY") or in blue ("LD"). "Vierkreis" is without a frame, too.
// Without a frame one colour marks what applies at the moment, everything else is ink or grey.
namespace akudiko_skin {
using esphome::Color;
enum class Skin { lcars, light, dark, voy, ld, ring_light, ring_dark };  // in the order of the setting

struct Colours {
  Color ground, ink, muted, middle, field, signal;
};
inline const Colours light{Color(233, 232, 227), Color(30, 31, 31), Color(92, 93, 89),
                           Color(110, 109, 103), Color(203, 202, 195), Color(191, 66, 10)};
inline const Colours dark{Color(27, 28, 30), Color(236, 235, 230), Color(169, 168, 161),
                          Color(150, 149, 143), Color(74, 75, 79), Color(255, 122, 51)};
inline const Colours ring_light{Color(255, 255, 255), Color(10, 10, 10), Color(92, 92, 95),
                                Color(10, 10, 10), Color(214, 214, 217), Color(225, 6, 0)};
inline const Colours ring_dark{Color(10, 10, 10), Color(255, 255, 255), Color(169, 169, 174),
                               Color(140, 140, 146), Color(62, 62, 66), Color(255, 45, 32)};
// Night mode draws shades of red only, see night.h.
inline const Colours night{Color(0, 0, 0), Color(255, 20, 0), Color(190, 0, 0),
                           Color(150, 0, 0), Color(85, 0, 0), Color(255, 25, 0)};
// Alerts fill the whole view, and warnings outside night mode.
inline const Colours yellow{Color(242, 194, 48), Color(30, 31, 31), Color(70, 60, 25),
                            Color(110, 88, 20), Color(201, 156, 20), Color(30, 31, 31)};
inline const Colours red{Color(196, 22, 28), Color(255, 255, 255), Color(255, 220, 218),
                         Color(255, 190, 186), Color(228, 96, 98), Color(255, 255, 255)};

inline const Colours ring_red{Color(225, 6, 0), Color(255, 255, 255), Color(255, 255, 255),
                              Color(255, 255, 255), Color(240, 120, 116), Color(255, 255, 255)};
inline const Colours ring_yellow{Color(255, 196, 0), Color(10, 10, 10), Color(60, 50, 10),
                                 Color(10, 10, 10), Color(214, 160, 0), Color(10, 10, 10)};

inline bool is_night{false};

// The designs without a frame.
inline bool is_ringed(int skin) { return skin == int(Skin::ring_light) || skin == int(Skin::ring_dark); }
inline bool is_plain(int skin) { return skin == int(Skin::light) || skin == int(Skin::dark) || is_ringed(skin); }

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

// Shades of the three LCARS designs.
inline const akudiko_lcars::Shades violet = akudiko_lcars::shades;
inline const akudiko_lcars::Shades navy{Color(24, 42, 78), Color(44, 74, 124), Color(82, 124, 178), Color(126, 166, 226),
                                        Color(134, 170, 212), Color(34, 66, 138), Color(62, 92, 152), Color(98, 122, 156)};
inline const akudiko_lcars::Shades dark_red{violet.plane, violet.net, violet.edge, violet.front, violet.muted,
                                            Color(40, 0, 0), Color(70, 0, 0), Color(120, 0, 0)};

// The frames in blue; what is red or yellow for a reason stays as it is.
inline void fill_with_blue() {
  using namespace akudiko_lcars;
  const Color cyan(110, 218, 236), ice(214, 243, 255);
  inactive = Color(70, 92, 122);
  orange = Color(74, 140, 224);
  purple = Color(116, 138, 176);
  blue = Color(128, 146, 248);
  peach = Color(176, 206, 244);
  clock_minutes = cyan;
  standard_palette = Palette{orange, purple, blue, peach, cyan, ice, cyan, Color(142, 170, 214), Color(150, 228, 242),
                             Color(30, 48, 84)};
}

// Called before each view is drawn.
inline void use(Skin skin, bool at_night) {
  akudiko_night::use(at_night);
  is_night = at_night;
  akudiko_lcars::reduced = is_plain(int(skin));
  akudiko_lcars::ringed = is_ringed(int(skin));
  akudiko_lcars::twin_angles = skin == Skin::voy || skin == Skin::ld;
  akudiko_lcars::shades = at_night ? dark_red : skin == Skin::ld ? navy : violet;
  if (skin == Skin::ld && !at_night) fill_with_blue();
  if (akudiko_lcars::reduced)
    fill_with(at_night ? night : skin == Skin::light ? light : skin == Skin::dark ? dark : skin == Skin::ring_light ? ring_light : ring_dark);
  akudiko_ring::colours = at_night ? akudiko_ring::Colours{Color(0, 0, 0), Color(70, 0, 0), Color(255, 20, 0)}
                                   : akudiko_ring::Colours{Color(10, 10, 10), Color(51, 51, 51), Color(255, 255, 255)};
}
}  // namespace akudiko_skin
