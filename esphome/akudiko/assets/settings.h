#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <string>
#include "lcars.h"

// Settings menu of the about page: which entry is shown and what comes next.
// The values belong to the entities of the firmware; nothing is stored here.
namespace akudiko_settings {

enum class Item { voice_volume, alarm_volume, brightness, design, wake_word, language, cutoff, okay_cutoff, training,
                  noise_filter, comparison, phone, doorbell, radio, screens };
constexpr int item_count = 15;
constexpr uint32_t idle_time = 30000;  // ms without a touch until the menu closes

// Names of the pages in the order of akudiko_lcars::page_order.
constexpr const char *page_names[] = {"UHR", "RAUMKLIMA", "WECKER", "ORTUNG", "WETTER",
                                      "WARNUNGEN", "MATHEMARCH", "KALENDER", "KAMERA", "RADIO", "KATHARCH", "WARMWASSER",
                                      "VORRAT", "ZIGARIA", "SOMA", "ZYXEL", "ANKER", "MIKROFONTEST", "ÜBER"};
static_assert(sizeof(page_names) / sizeof(page_names[0]) == akudiko_lcars::pages);

// Options of the entity "AKUDIKO Design", in the order of akudiko_skin::Skin.
constexpr const char *design_names[] = {"LCARS", "HELL", "DUNKEL", "LCARS VOY", "LCARS LD",
                                        "VIERKREIS HELL", "VIERKREIS DUNKEL"};

struct Values {
  float voice_volume{0};                                                // dB
  float alarm_volume{0}, brightness{0}, cutoff{0}, okay_cutoff{0};      // percent
  std::string wake_word, language, noise_filter;
  int design{0};       // position in design_names
  uint32_t hidden{0};  // bit per hidden page
  uint32_t missing{0}; // and per page that does not exist here
  std::string radio;   // search term, empty for all
};

class Menu {
 public:
  bool open() const { return open_; }
  bool in_screens() const { return in_screens_; }
  Item item() const { return static_cast<Item>(item_); }
  int item_number() const { return item_ + 1; }
  // Entry of the submenu as position in page_order; clock and about are always shown.
  int screen() const { return screen_; }
  static constexpr int screen_count = akudiko_lcars::pages - 2;
  // Pages of integrations that are missing are left out.
  int screen_number(uint32_t missing) const { return counted(1, screen_ + 1, missing); }
  int screens(uint32_t missing) const { return counted(1, screen_count + 1, missing); }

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

  void next(uint32_t missing = 0) {
    if (in_screens_) do screen_ = screen_ % screen_count + 1; while (missing & (1u << akudiko_lcars::page_order[screen_]));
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
  static int counted(int from, int to, uint32_t missing) {
    int count = 0;
    for (int i = from; i < to; ++i) count += !(missing & (1u << akudiko_lcars::page_order[i]));
    return count;
  }
  bool open_{false}, in_screens_{false};
  int item_{0}, screen_{1};
  uint32_t touched_{0};
};

// Values that are changed on the level display, in percent or dB; the bar reaches from "start" to "end".
struct Range {
  float lowest{0}, highest{0}, step{0}, start{0}, end{100};
  bool valid() const { return step > 0; }
};
inline Range range_of(Item item) {
  switch (item) {
    case Item::voice_volume: return {-27, 12, 3, -30, 12};
    case Item::alarm_volume: return {30, 100, 10};
    case Item::brightness: return {10, 100, 10};
    case Item::cutoff:
    case Item::okay_cutoff: return {20, 95, 5};
    default: return {};
  }
}

// Tap or drag on the level display. The value applies when the finger is lifted.
class Slider {
 public:
  // The finger may touch a bit above or below the bar.
  bool begin(int x, int y, const Range &range) {
    active_ = range.valid() && akudiko_lcars::level_bar.contains(x, y, reach);
    range_ = range;
    if (active_) move(x);
    return active_;
  }
  // True if the value has changed.
  bool move(int x) {
    if (!active_) return false;
    const auto &bar = akudiko_lcars::level_bar;
    const float touched = range_.start + (range_.end - range_.start) * float(x - bar.x) / float(bar.width);
    const float value = std::max(range_.lowest, std::min(range_.highest, std::round(touched / range_.step) * range_.step));
    const bool changed = value != value_;
    value_ = value;
    return changed;
  }
  bool active() const { return active_; }
  float value() const { return value_; }
  void cancel() { active_ = false; }

 private:
  static constexpr int reach = 18;
  bool active_{false};
  float value_{0};
  Range range_;
};
inline Slider slider;

inline Menu menu;

}  // namespace akudiko_settings
