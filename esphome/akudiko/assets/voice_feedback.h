#pragma once

#include <string_view>

namespace akudiko_feedback {

// Exact marker supplied by the conversation agent, also with a full stop. Do not
// match ordinary sentences containing "nicht" or "Fehler": they can be valid answers.
inline bool is_marker(std::string_view text, std::string_view marker) {
  constexpr std::string_view surrounding = " \t\r\n.";
  const auto first = text.find_first_not_of(surrounding);
  if (first == std::string_view::npos) return false;
  const auto last = text.find_last_not_of(surrounding);
  return text.substr(first, last - first + 1) == marker;
}
inline bool is_denied(std::string_view text) { return is_marker(text, "AKUDIKO_DENIED"); }
inline bool is_confirmed(std::string_view text) { return is_marker(text, "AKUDIKO_OK"); }

// All methods are called by main-loop automations. One tone per request.
class Session {
 public:
  void begin() {
    active_ = true;
    cancelled_ = false;
    reply_ = false;
    denied_ = false;
    confirmed_ = false;
  }
  bool ensure_started() {
    if (active_) return false;
    begin();
    return true;
  }
  void reply() { if (active_) reply_ = true; }
  void cancel() { cancelled_ = true; }
  bool fail() {
    if (!active_ || cancelled_ || denied_ || confirmed_) return false;
    denied_ = true;
    return true;
  }
  bool confirm() {
    if (!active_ || cancelled_ || denied_ || confirmed_) return false;
    reply_ = true;
    confirmed_ = true;
    return true;
  }
  // Text without a request is an announcement. It is spoken and never followed by a tone.
  bool announce() {
    if (active_) return false;
    begin();
    cancel();
    return true;
  }
  bool end() {
    const bool notify = active_ && !reply_ && fail();
    active_ = false;
    return notify;
  }
  // The spoken reply is replaced by a tone.
  bool silenced() const { return denied_ || confirmed_; }
  bool active() const { return active_; }

 private:
  bool active_{false};
  bool cancelled_{false};
  bool reply_{false};
  bool denied_{false};
  bool confirmed_{false};
};

inline Session session;

}  // namespace akudiko_feedback
