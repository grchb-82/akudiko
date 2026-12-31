#pragma once

#include <string>
#include <string_view>

namespace akudiko_feedback {

// Exact marker supplied by the conversation agent, also with a full stop. Do not
// match ordinary sentences containing "nicht" or "Fehler": they can be valid answers.
// Every other text with the beginning of a marker is a refusal too, so that none is ever read aloud.
inline bool is_marker(std::string_view text, std::string_view marker) {
  constexpr std::string_view surrounding = " \t\r\n.";
  const auto first = text.find_first_not_of(surrounding);
  if (first == std::string_view::npos) return false;
  const auto last = text.find_last_not_of(surrounding);
  return text.substr(first, last - first + 1) == marker;
}
inline bool is_confirmed(std::string_view text) { return is_marker(text, "AKUDIKO_OK"); }
// Home Assistant gives the answer on another player.
inline bool is_elsewhere(std::string_view text) { return is_marker(text, "AKUDIKO_ELSEWHERE"); }
inline bool is_denied(std::string_view text) {
  return text.find("AKUDIKO_") != std::string_view::npos && !is_confirmed(text) && !is_elsewhere(text);
}

// Why a request ended without a result.
enum class Failure { refused, not_understood, service };
// Error codes of the voice pipeline. "stt-no-text-recognized" is the only one without a fault.
inline Failure failure_of(std::string_view code) {
  return code == "stt-no-text-recognized" ? Failure::not_understood : Failure::service;
}
// Another AKUDIKO heard the same wake word first and carries the request out.
inline bool answered_elsewhere(std::string_view code) { return code == "duplicate_wake_up_detected"; }
inline const char *text_of(Failure failure) {
  return failure == Failure::service ? "SPRACHDIENST" : failure == Failure::not_understood ? "NICHT VERSTANDEN"
                                                                                           : "ABGELEHNT";
}
// On the display while the refusal is shown; the reason comes from the integration.
inline Failure shown = Failure::refused;
inline std::string shown_reason;

// All methods are called by main-loop automations. One tone per request.
class Session {
 public:
  void begin() {
    active_ = true;
    cancelled_ = false;
    reply_ = false;
    denied_ = false;
    confirmed_ = false;
    hushed_ = false;
    continued_ = false;
    failure_ = Failure::refused;
    reason_.clear();
  }
  // Neither a wake word nor a tap: the microphone has opened again after a question of AKUDIKO.
  bool ensure_started() {
    if (active_) return false;
    begin();
    continued_ = true;
    return true;
  }
  void reply() { if (active_) reply_ = true; }
  void cancel() { cancelled_ = true; }
  bool fail(Failure failure = Failure::refused) {
    if (!active_ || cancelled_ || denied_ || confirmed_) return false;
    denied_ = true;
    // The integration also reports sentences that make no sense in this way.
    const bool misheard = failure == Failure::refused && reason_ == text_of(Failure::not_understood);
    failure_ = misheard ? Failure::not_understood : failure;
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
  // A marker that needs no tone, for example because the request was cancelled before.
  void hush() { hushed_ = true; }
  // The reply is replaced by a tone, or is not meant to be heard at all.
  bool silenced() const { return denied_ || confirmed_ || hushed_; }
  bool continued() const { return continued_; }
  bool active() const { return active_; }
  Failure failure() const { return failure_; }
  // Sent before the refusal itself.
  void explain(const std::string &reason) { reason_ = reason; }
  std::string reason() const { return failure_ == Failure::refused ? reason_ : ""; }

 private:
  bool active_{false};
  bool cancelled_{false};
  bool reply_{false};
  bool denied_{false};
  bool confirmed_{false};
  bool hushed_{false};
  bool continued_{false};
  Failure failure_{Failure::refused};
  std::string reason_;
};

inline Session session;

}  // namespace akudiko_feedback
