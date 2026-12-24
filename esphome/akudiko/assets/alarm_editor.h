#pragma once

// Sets the time of an alarm by swiping vertically over its hours or minutes.
// Pure logic without device state; runs on the main loop.
#include <cstdlib>

namespace akudiko_alarm {
enum class Field { none, hours, minutes };

class Editor {
 public:
  // A touch has started on a field; it becomes a change once the finger moves vertically.
  void begin(Field field, int minute) {
    field_ = field;
    minute_ = minute;
    steps_ = 0;
    active_ = false;
  }
  // Offset from the start of the touch; returns whether the shown time has changed.
  bool drag(int dx, int dy) {
    if (field_ == Field::none) return false;
    if (!active_) {
      if (std::abs(dy) < start_px || std::abs(dy) <= std::abs(dx)) return false;
      active_ = true;
    }
    const int steps = -dy / (field_ == Field::hours ? hour_px : minute_px);  // upwards = later
    const bool changed = steps != steps_;
    steps_ = steps;
    return changed;
  }
  void cancel() { begin(Field::none, 0); }

  Field active_field() const { return active_ ? field_ : Field::none; }
  // Hours and minutes turn independently of each other.
  int minute() const {
    const int hours = minute_ / 60, minutes = minute_ % 60;
    return field_ == Field::hours ? wrap(hours + steps_, 24) * 60 + minutes : hours * 60 + wrap(minutes + steps_, 60);
  }

 private:
  static constexpr int start_px = 10, hour_px = 14, minute_px = 8;
  static int wrap(int value, int count) { return ((value % count) + count) % count; }

  Field field_{Field::none};
  int minute_{0}, steps_{0};
  bool active_{false};
};
inline Editor editor;
}  // namespace akudiko_alarm
