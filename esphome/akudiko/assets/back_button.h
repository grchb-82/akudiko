#pragma once
#include <cstdint>

// Gestures of the single button on the back of the pod.
namespace akudiko_button {

enum class Gesture { none, single, twice, hold };

constexpr uint32_t hold_ms = 1000;    // held this long
constexpr uint32_t second_ms = 400;   // time for the second press

// Fed with the debounced button state and the time, in every main loop pass.
class Button {
 public:
  Gesture update(bool pressed, uint32_t now) {
    if (pressed && !down_) {
      down_ = true;
      held_ = false;
      since_ = now;
      return Gesture::none;
    }
    if (pressed) {
      if (held_ || now - since_ < hold_ms) return Gesture::none;
      // A short press just before the long one is still reported, one pass earlier.
      if (waiting_) {
        waiting_ = false;
        return Gesture::single;
      }
      held_ = true;
      return Gesture::hold;
    }
    if (down_) {
      down_ = false;
      if (held_) return Gesture::none;
      if (waiting_) {
        waiting_ = false;
        return Gesture::twice;
      }
      waiting_ = true;
      since_ = now;
      return Gesture::none;
    }
    if (waiting_ && now - since_ >= second_ms) {
      waiting_ = false;
      return Gesture::single;
    }
    return Gesture::none;
  }

 private:
  bool down_{false}, held_{false}, waiting_{false};
  uint32_t since_{0};  // start of the press, or of the wait for the second one
};

inline Button button;

}  // namespace akudiko_button
