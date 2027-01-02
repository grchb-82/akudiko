#pragma once
#include <algorithm>
#include <cstdint>
#include "esphome/components/display/display.h"
#include "smooth.h"

// Shared geometry of the round 240 x 240 display. Drawing and touch use the
// same rectangles, so a visible button is always the active button.
namespace akudiko_lcars {
using esphome::Color;
using esphome::display::Display;

constexpr int size = 240;
constexpr int gap = 4;

struct Box {
  int x, y, width, height;
  // Touch areas may extend beyond the drawn shape for reliable operation.
  bool contains(int px, int py, int margin = 0) const {
    return px >= x - margin && px < x + width + margin && py >= y - margin && py < y + height + margin;
  }
  void draw(Display &it, Color color) const { it.filled_rectangle(x, y, width, height, color); }
};

struct Palette {
  Color primary, secondary, accent, highlight;  // coloured frame
  Color label, value, unit, detail;             // text on black
  Color bar, bar_off;
};
// Background of the views and the text on coloured fields.
inline Color ground(0, 0, 0);
// Views without a frame, and the only colour that stands out in them, see skin.h.
inline bool reduced{false};
// These views with a ring at the edge, see ring.h.
inline bool ringed{false};
inline Color signal_color(255, 153, 102);
// The night mode exchanges these colours, see night.h.
inline Color white(255, 255, 255), offline(255, 85, 68), inactive(110, 100, 130);
// Two angles that meet near the top instead of the usual frame, see twin_angles.h.
inline bool twin_angles{false};
// Further shades: planes and lines of the location, and rows of the frame with two angles.
struct Shades {
  Color plane, net, edge, front, muted;       // location
  Color marked, marked_off, past;             // row that applies now, its unlit segments, and what is over
};
inline Shades shades{Color(61, 51, 80), Color(79, 67, 112), Color(138, 111, 156), Color(204, 153, 204), Color(183, 148, 196),
                     Color(82, 56, 112), Color(116, 86, 148), Color(128, 108, 138)};
inline Color clock_minutes(153, 153, 255);  // minutes of the clock if they have an own line
inline Color orange(255, 153, 102), purple(204, 153, 204), blue(153, 153, 255), peach(255, 204, 153);
inline Palette standard_palette{orange, purple, blue, peach, purple, peach, orange, blue, peach, Color(61, 51, 80)};
inline const Palette red_palette{Color(255, 85, 68), Color(255, 170, 153), Color(255, 170, 153), Color(255, 85, 68),
                               Color(255, 170, 153), white, Color(255, 85, 68), Color(255, 170, 153),
                               Color(255, 85, 68), Color(74, 31, 28)};
inline const Palette yellow_palette{Color(255, 204, 51), Color(255, 230, 153), Color(255, 230, 153), Color(255, 204, 51),
                                  Color(255, 230, 153), white, Color(255, 204, 51), Color(255, 230, 153),
                                  Color(255, 204, 51), Color(74, 60, 20)};
inline const Palette green_palette{Color(102, 204, 119), Color(170, 230, 170), Color(170, 230, 170), Color(102, 204, 119),
                                 Color(170, 230, 170), white, Color(102, 204, 119), Color(170, 230, 170),
                                 Color(102, 204, 119), Color(26, 66, 34)};

// ---- Angle frame ("Winkel"): coloured band on the top, left and bottom ------
namespace angle {
constexpr int band = 46;
constexpr int radius = 16;
constexpr Box header{0, 0, 158, 88};
constexpr Box corner{162, 0, size - 162, band};
constexpr Box accent{0, 91, band, 36};
constexpr Box highlight{0, 131, band, 24};
constexpr Box footer{0, 159, 118, size - 159};
constexpr Box action{122, 195, size - 122, size - 195};
constexpr Box panel{band, band, size - band, 195 - band};
}  // namespace angle

// ---- Double angle frame ("Doppelwinkel"): two panels with a centre bar ------
namespace double_angle {
constexpr int band = 52;
constexpr int inner_radius = 12;
constexpr int outer_radius = 16;
constexpr Box top_accent{0, 0, band, 58};
constexpr Box upper{0, 62, band, 51};
constexpr Box upper_bar{band, 102, 78, 11};
constexpr Box upper_middle{134, 102, 40, 11};
constexpr Box upper_end{178, 102, size - 178, 11};
constexpr Box lower{0, 117, band, 56};
constexpr Box lower_bar{band, 117, 49, 10};
constexpr Box lower_middle{105, 117, 85, 10};
constexpr Box lower_end{194, 117, size - 194, 10};
constexpr Box bottom{0, 177, band, size - 177};
}  // namespace double_angle

// ---- Touch controls ---------------------------------------------------------
constexpr int touch_margin = 4;  // half the space between two buttons
constexpr Box minus_button{60, 163, 68, 28};
constexpr Box plus_button{136, 163, 68, 28};
constexpr Box hours_field{54, 72, 60, 82};         // alarm time: swipe up or down
constexpr Box minutes_field{114, 72, 80, 82};
constexpr Box climate_minus{62, 169, 64, 32};
constexpr Box climate_plus{134, 169, 64, 32};
constexpr Box climate_power{0, 175, 54, 65};      // bottom left segment
constexpr Box climate_preset{0, 115, 54, 60};     // segment above it
constexpr Box snooze_button{60, 137, 72, 50};
constexpr Box stop_button{140, 137, 76, 50};
constexpr Box action_button{angle::action};       // bottom right segment
constexpr Box next_button{40, 0, 118, 48};        // header: next alarm slot
constexpr Box mode_button{0, 88, 52, 41};         // accent segment
constexpr Box days_button{0, 129, 52, 40};        // highlight segment
constexpr Box alarm_switch{days_button};          // clock: next active alarm
constexpr Box mode_switch{days_button};           // location: cube or list
constexpr Box floor_plan{62, 76, 151, 87};        // location: map, opens the zoom
constexpr Box beacon_button{0, 172, 118, 68};     // location: next beacon, bottom left segment
constexpr Box footer_button{beacon_button};       // settings, warnings, learning plan and weather
constexpr Box menu_next{days_button};             // settings: next entry
constexpr Box level_bar{60, 141, 147, 12};        // settings: tap or drag to change the value
// The room climate of the frame with two angles has its own places.
struct ClimateFields { Box minus, plus, power, preset; };
inline const ClimateFields &climate_fields() {
  static constexpr ClimateFields usual{climate_minus, climate_plus, climate_power, climate_preset};
  static constexpr ClimateFields twin{{58, 150, 46, 40}, {174, 150, 46, 40}, days_button, mode_button};
  static constexpr ClimateFields ring{{41, 148, 50, 50}, {149, 148, 50, 50}, {60, 198, 120, 42}, {92, 148, 56, 50}};
  return twin_angles ? twin : ringed ? ring : usual;
}

inline void draw_angle(Display &it, const Palette &color, Color accent) {
  using namespace angle;
  it.fill(ground);
  header.draw(it, color.primary);
  corner.draw(it, color.secondary);
  angle::accent.draw(it, accent);
  highlight.draw(it, color.highlight);
  footer.draw(it, color.secondary);
  action.draw(it, color.primary);
  // Black panel with two rounded corners on the left.
  const int bottom = panel.y + panel.height;
  it.filled_rectangle(panel.x + radius, panel.y, panel.width - radius, panel.height, ground);
  it.filled_rectangle(panel.x, panel.y + radius, radius, panel.height - 2 * radius, ground);
  it.filled_circle(panel.x + radius, panel.y + radius, radius, ground);
  it.filled_circle(panel.x + radius, bottom - radius - 1, radius, ground);
}

inline void draw_double_angle(Display &it, const Palette &color) {
  using namespace double_angle;
  it.fill(ground);
  top_accent.draw(it, color.accent);
  upper.draw(it, color.primary);
  upper_bar.draw(it, color.primary);
  upper_middle.draw(it, color.highlight);
  upper_end.draw(it, color.secondary);
  lower.draw(it, color.secondary);
  lower_bar.draw(it, color.secondary);
  lower_middle.draw(it, color.accent);
  lower_end.draw(it, color.primary);
  bottom.draw(it, color.highlight);
  // Outer corners where both angles meet at the left edge.
  const int upper_end_y = upper.y + upper.height;
  it.filled_rectangle(0, upper_end_y - outer_radius, outer_radius, outer_radius, ground);
  it.filled_circle(outer_radius, upper_end_y - outer_radius - 1, outer_radius, color.primary);
  it.filled_rectangle(0, lower.y, outer_radius, outer_radius, ground);
  it.filled_circle(outer_radius, lower.y + outer_radius, outer_radius, color.secondary);
  // Inner corners between band and centre bar.
  it.filled_rectangle(band, upper_bar.y - inner_radius, inner_radius, inner_radius, color.primary);
  it.filled_circle(band + inner_radius, upper_bar.y - inner_radius - 1, inner_radius, ground);
  const int lower_bar_end = lower_bar.y + lower_bar.height;
  it.filled_rectangle(band, lower_bar_end, inner_radius, inner_radius, color.secondary);
  it.filled_circle(band + inner_radius, lower_bar_end + inner_radius, inner_radius, ground);
}

// Level display without a frame: a row of dots, the one that applies stands out.
inline void draw_dots(Display &it, const Palette &color, int lit, int count) {
  const float step = float(level_bar.width) / count, y = level_bar.y + level_bar.height / 2.0f;
  for (int i = 0; i < count; ++i) {
    const bool current = i == lit - 1;
    akudiko_smooth::disc(it, level_bar.x + (i + 0.5f) * step, y, current ? 5.5f : 3.0f,
                         current ? signal_color : i < lit ? color.bar : color.bar_off, ground);
  }
}
// Level display; `lit` segments of `count` are active.
inline void draw_bar(Display &it, const Palette &color, int lit, int count = 10) {
  if (reduced) return draw_dots(it, color, lit, count);
  constexpr int left = level_bar.x, top = level_bar.y, width = level_bar.width, height = level_bar.height, space = 3;
  const int segment = (width - (count - 1) * space) / count;
  for (int i = 0; i < count; ++i)
    it.filled_rectangle(left + i * (segment + space), top, segment, height, i < lit ? color.bar : color.bar_off);
}

// ---- View selection -----------------------------------------------------------
constexpr int pages = 19;  // the first views are the pages
enum class View { home, climate, microphone, clock_alarm, anchor, location, weather, about, warnings, learning, calendar,
                  camera, radio, katharch, hot_water, stock, detergent, soma, network, voice, authorization, red_alert, yellow_alert, wake_alarm,
                  startup, denied, confirmed, connection };
// All pages in the swipe order. Clock and about, which leads to the settings, cannot be hidden.
constexpr int page_order[pages] = {0, 1, 3, 5, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 4, 2, 7};
constexpr uint32_t never_hidden = 1u << 0 | 1u << 7;
inline int order_index(int page) {
  for (int i = 0; i < pages; ++i)
    if (page_order[i] == page) return i;
  return 0;
}
// Next page that is not hidden; "hidden" has one bit per page.
inline int neighbour(int page, int step, uint32_t hidden) {
  int index = order_index(page);
  do {
    index = (index + step + pages) % pages;
  } while (hidden & ~never_hidden & (1u << page_order[index]));
  return page_order[index];
}
inline View view(int page, bool boot, int alert, bool alarm, bool auth, bool denied, bool confirmed, int voice,
                 bool connection) {
  if (alert == 2) return View::red_alert;
  if (alert == 1) return View::yellow_alert;
  if (alarm) return View::wake_alarm;
  if (boot) return View::startup;
  if (denied) return View::denied;
  if (confirmed) return View::confirmed;
  if (auth) return View::authorization;
  if (voice) return View::voice;
  if (connection) return View::connection;
  return static_cast<View>(std::max(0,std::min(pages-1,page)));
}
}  // namespace akudiko_lcars
