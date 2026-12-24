#pragma once

// Decides when a restarted pod may be greeted. The integration chooses the
// persons and speaks; the pod only reports that it has just been switched on.
#include <cstdint>

namespace akudiko_greeting {
constexpr uint32_t window_ms = 60000;       // time to find a beacon after the connection
constexpr uint32_t latest_start_ms = 300000;  // a later first connection is no longer a start

class Greeting {
 public:
  // `ready` is true once Home Assistant is connected and the clock is shown.
  // A reconnection never opens a second window.
  bool open(uint32_t now, bool ready) {
    if (state_ == State::waiting) {
      if (now >= latest_start_ms) state_ = State::closed;
      else if (ready) {
        state_ = State::open;
        opened_ms_ = now;
      }
    }
    if (state_ == State::open && now - opened_ms_ >= window_ms) state_ = State::closed;
    return state_ == State::open && ready;
  }
  // Returns false if the window is closed; each start allows one greeting.
  bool accept() {
    if (state_ != State::open) return false;
    state_ = State::closed;
    return true;
  }

 private:
  enum class State { waiting, open, closed };
  State state_{State::waiting};
  uint32_t opened_ms_{0};
};

inline Greeting greeting;
}  // namespace akudiko_greeting
