#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <string>
#include "lcars.h"

// Settings menu of the about page: which entry is shown and what comes next.
// The values belong to the entities of the firmware; nothing is stored here.
namespace akudiko_settings {

enum class Item { voice_volume, alarm_volume, brightness, language, cutoff, screens };
constexpr int item_count = 6;
constexpr uint32_t idle_time = 30000;  // ms without a touch until the menu closes

// Names of the pages in the order of akudiko_lcars::page_order.
constexpr const char *page_names[] = {"UHR", "RAUMKLIMA", "WECKER", "ORTUNG", "WETTER",
                                      "WARNUNGEN", "MATHEMARCH", "ANKER", "MIKROFONTEST", "ÜBER"};
static_assert(sizeof(page_names) / sizeof(page_names[0]) == akudiko_lcars::pages);

struct Values {
  float voice_volume{0}, alarm_volume{0}, brightness{0}, cutoff{0};  // percent
  std::string language;
  uint32_t hidden{0};  // bit per hidden page
};

class Menu {
 public:
  bool open() const { return open_; }
  bool in_screens() const { return in_screens_; }
  Item item() const { return static_cast<Item>(item_); }
  int item_number() const { return item_ + 1; }
  // Entry of the submenu as position in page_order; clock and about are always shown.
  int screen() const { return screen_; }
  int screen_number() const { return screen_; }
  static constexpr int screen_count = akudiko_lcars::pages - 2;

  void show(uint32_t now) {
    open_ = true;
    in_screens_ = false;
    item_ = 0;
    screen_ = 1;
    touched_ = now;
  }
  void close() { open_ = in_screens_ = false; }
  void touched(uint32_t now) { touched_ = now; }
  bool idle(uint32_t now) const { return open_ && now - touched_ >= idle_time; }

  void next() {
    if (in_screens_) screen_ = screen_ % screen_count + 1;
    else item_ = (item_ + 1) % item_count;
  }
  void enter_screens() {
    in_screens_ = true;
    screen_ = 1;
  }
  // From the submenu back to the menu, from there back to the about page.
  void back() {
    if (in_screens_) in_screens_ = false;
    else open_ = false;
  }

 private:
  bool open_{false}, in_screens_{false};
  int item_{0}, screen_{1};
  uint32_t touched_{0};
};

// Next step of a value; after the highest one it starts again with the lowest one.
inline float next_value(float value, float lowest, float highest, float step) {
  if (!std::isfinite(value) || value < lowest || value >= highest - 0.5f) return lowest;
  return std::min(highest, (std::floor((value + 0.5f) / step) + 1.0f) * step);
}

inline Menu menu;

}  // namespace akudiko_settings
