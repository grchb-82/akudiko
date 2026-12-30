#pragma once

// After a spoken answer the microphone opens again without a wake word, if the integration asks for it
// (talk.py). Nobody has to speak then: silence closes it again, without a tone or a message.
#include <cstdint>
#include <string>

namespace akudiko_talk {
// The voice activity detection of Home Assistant reports a speaker about a second late.
constexpr uint32_t patience = 6000;

class FollowUp {
 public:
  // A question of AKUDIKO waits for its answer as long as Home Assistant does.
  void answered(const std::string &text, bool battle) {
    // As REQUIRED in voice_code.py of the integration
    question_ = battle || text == "Autorisierung erforderlich." || (!text.empty() && text.back() == '?');
  }
  void open(uint32_t now) {
    open_ = true;
    spoken_ = false;
    since_ = now;
  }
  // The time counts from when the microphone is really open.
  void listening(uint32_t now) { since_ = now; }
  void spoken() { spoken_ = true; }
  void close() { open_ = false; }
  bool active() const { return open_; }
  // Something was heard that was perhaps not meant for the device, for example a television.
  bool casual() const { return open_ && !question_; }
  bool expired(uint32_t now) const { return casual() && !spoken_ && now - since_ >= patience; }

 private:
  bool open_{false}, spoken_{false}, question_{false};
  uint32_t since_{0};
};

inline FollowUp follow_up;
}  // namespace akudiko_talk
