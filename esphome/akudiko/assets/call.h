#pragma once
#include <cstdint>
#include <string>

// Voice call between two pods: states and timeouts. No hardware, no network.
// Speech is only sent while the talk button is held.
namespace akudiko_call {

constexpr uint32_t ring_time = 30000;      // ms until an unanswered call ends
constexpr uint32_t lost_time = 20000;      // ms without any packet of the peer; bridges a short Wi-Fi outage
constexpr uint32_t weak_time = 2000;       // ms without any packet until the display says so
constexpr uint32_t silent_time = 120000;   // ms of a call in which nobody speaks
constexpr uint32_t talk_time = 60000;      // longest single transmission
constexpr uint32_t status_time = 500;      // ms between status packets
constexpr uint32_t note_time = 3000;       // ms the result stays on the display

enum class Phase { idle, calling, ringing, connected };
// Packet types. A status packet says whether the sender has a connected call.
enum class Type : uint8_t { waiting = 1, answered = 2, audio = 3, end = 4 };
// Reason of an ended call, also the payload of an end packet.
enum class Reason : uint8_t { none = 0, ended = 1, declined = 2, busy = 3, no_answer = 4, lost = 5, interrupted = 6 };

class Session {
 public:
  Phase phase() const { return phase_; }
  bool active() const { return phase_ != Phase::idle; }
  bool shown(uint32_t now) const { return active() || (reason_ != Reason::none && now - ended_ < note_time); }
  bool caller() const { return caller_; }
  Reason reason() const { return reason_; }
  const std::string &name() const { return name_; }
  bool talking() const { return talking_; }
  bool receiving(uint32_t now) const { return heard_audio_ && now - audio_ < 400; }
  // Nothing arrives at the moment, but the call goes on.
  bool interrupted(uint32_t now) const { return phase_ == Phase::connected && now - heard_ >= weak_time; }

  bool begin(bool caller, const std::string &name, uint32_t now) {
    if (active()) return false;
    phase_ = caller ? Phase::calling : Phase::ringing;
    caller_ = caller;
    name_ = name;
    reason_ = Reason::none;
    talking_ = false;
    heard_audio_ = false;
    started_ = heard_ = spoken_ = now;
    status_ = now - status_time;
    return true;
  }

  void accept(uint32_t now) {
    if (phase_ != Phase::ringing) return;
    connect(now);
    status_ = now - status_time;  // tell the caller at once
  }

  void finish(Reason reason, uint32_t now) {
    if (!active()) return;
    phase_ = Phase::idle;
    talking_ = false;
    reason_ = reason;
    ended_ = now;
  }

  // Hanging up: declining a ringing call reads differently for the caller.
  Reason hang_up(uint32_t now) {
    const Reason reason = phase_ == Phase::ringing ? Reason::declined : Reason::ended;
    finish(reason, now);
    return reason;
  }

  void talk(bool on, uint32_t now) {
    on = on && phase_ == Phase::connected;
    if (on && !talking_) talk_started_ = now;
    talking_ = on;
    if (on) spoken_ = now;
  }

  // A packet that passed the authentication.
  void received(Type type, Reason reason, uint32_t now) {
    if (!active()) return;
    heard_ = now;
    if (type == Type::end) {
      finish(reason == Reason::declined || reason == Reason::busy ? reason : Reason::ended, now);
    } else if (caller_ && phase_ == Phase::calling && (type == Type::answered || type == Type::audio)) {
      connect(now);
    }
    if (type == Type::audio && phase_ == Phase::connected) {
      heard_audio_ = true;
      audio_ = spoken_ = now;
    }
  }

  // Returns the reason if a timeout ended the call just now.
  Reason tick(uint32_t now) {
    if (!active()) return Reason::none;
    if (talking_ && now - talk_started_ >= talk_time) talking_ = false;
    if (talking_) spoken_ = now;
    Reason reason = Reason::none;
    if (now - heard_ >= lost_time) reason = Reason::lost;
    else if (phase_ != Phase::connected && now - started_ >= ring_time) reason = Reason::no_answer;
    else if (phase_ == Phase::connected && now - spoken_ >= silent_time) reason = Reason::ended;
    if (reason != Reason::none) finish(reason, now);
    return reason;
  }

  bool status_due(uint32_t now) {
    if (!active() || now - status_ < status_time) return false;
    status_ = now;
    return true;
  }
  Type status() const { return phase_ == Phase::connected ? Type::answered : Type::waiting; }

 private:
  void connect(uint32_t now) {
    phase_ = Phase::connected;
    spoken_ = now;
  }

  Phase phase_{Phase::idle};
  Reason reason_{Reason::none};
  std::string name_;
  bool caller_{false}, talking_{false}, heard_audio_{false};
  uint32_t started_{0}, heard_{0}, spoken_{0}, status_{0}, ended_{0}, talk_started_{0}, audio_{0};
};

inline Session session;

}  // namespace akudiko_call
