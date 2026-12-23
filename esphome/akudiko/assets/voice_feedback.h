#pragma once

#include <string_view>

namespace akudiko_feedback {

// Exact marker supplied by the conversation agent. Do not match ordinary
// sentences containing "nicht" or "Fehler": they can be valid answers.
inline bool is_denied(std::string_view text) {
  constexpr std::string_view whitespace = " \t\r\n";
  const auto first = text.find_first_not_of(whitespace);
  if (first == std::string_view::npos) return false;
  const auto last = text.find_last_not_of(whitespace);
  return text.substr(first, last - first + 1) == "AKUDIKO_DENIED";
}

// All methods are called by main-loop automations. One error cue per request.
class Session {
 public:
  void begin() {
    active_ = true;
    cancelled_ = false;
    reply_ = false;
    denied_ = false;
  }
  bool ensure_started() {
    if (active_) return false;
    begin();
    return true;
  }
  void reply() { if (active_) reply_ = true; }
  void cancel() { cancelled_ = true; }
  bool fail() {
    if (!active_ || cancelled_ || denied_) return false;
    denied_ = true;
    return true;
  }
  bool end() {
    const bool notify = active_ && !reply_ && fail();
    active_ = false;
    return notify;
  }
  bool denied() const { return denied_; }
  bool active() const { return active_; }

 private:
  bool active_{false};
  bool cancelled_{false};
  bool reply_{false};
  bool denied_{false};
};

inline Session session;

}  // namespace akudiko_feedback
