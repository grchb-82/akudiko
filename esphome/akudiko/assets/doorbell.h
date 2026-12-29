#pragma once
#include <new>
#include "doorbell_sound.h"
#include "transfer.h"

// The doorbell: page "Klingel anlernen" of the settings, and the picture of the camera when it
// rings. Recognition is in doorbell_sound.h; drawing and network are elsewhere.
namespace akudiko_doorbell {

// Needs 35 KB in the external memory, but only if the doorbell is used.
struct Hearing {
  Ear ear;
  Listener listener;
  Learner learner;
};
inline Hearing *hearing{nullptr};
inline bool prepare() {
  if (hearing != nullptr) return true;
#ifdef ESP_PLATFORM
  void *memory = heap_caps_malloc(sizeof(Hearing), MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
#else
  void *memory = std::malloc(sizeof(Hearing));
#endif
  if (memory != nullptr) hearing = new (memory) Hearing();
  return hearing != nullptr;
}

// ---- Learning ------------------------------------------------------------------------
enum class Phase { closed, start, listen, finished, failed };

class Session {
 public:
  static constexpr uint32_t patience = 120000;  // ms for the way to the door

  Phase phase() const { return phase_; }
  bool active() const { return phase_ != Phase::closed; }
  // The microphone belongs to the page; the wake word has to wait.
  bool recording() const { return phase_ == Phase::listen; }
  const char *problem() const { return problem_; }
  int found() const { return found_; }
  int heard() const { return heard_; }
  // The last sound was the one that has been collected so far.
  bool matched() const { return matched_; }
  int seconds_left(uint32_t now) const {
    return now - started_ < patience ? int((patience - (now - started_) + 999) / 1000) : 0;
  }

  void open() { phase_ = Phase::start; }
  void close() { phase_ = Phase::closed; }
  void fail(const char *problem) {
    if (!active()) return;
    problem_ = problem;
    phase_ = Phase::failed;
  }
  void start(uint32_t now) {
    if (phase_ == Phase::closed || phase_ == Phase::listen) return;
    if (!prepare()) return fail("SPEICHER VOLL");
    hearing->learner.reset();
    found_ = heard_ = 0;
    matched_ = false;
    started_ = now;
    phase_ = Phase::listen;
  }
  void feed(const Step &step, uint32_t now) {
    if (phase_ != Phase::listen) return;
    auto &learner = hearing->learner;
    learner.feed(step);
    if (learner.heard() == heard_) return;
    heard_ = learner.heard();
    matched_ = learner.found() > found_;
    found_ = learner.found();
    started_ = now;
    if (learner.done()) phase_ = Phase::finished;
  }
  // True if the display changes.
  bool tick(uint32_t now) {
    if (phase_ == Phase::listen && now - started_ >= patience) fail("ZEIT ABGELAUFEN");
    const int state = int(phase_) * 1000 + (phase_ == Phase::listen ? heard_ * 10 + found_ : 0);
    const bool changed = state != shown_;
    shown_ = state;
    return changed;
  }

 private:
  Phase phase_{Phase::closed};
  uint32_t started_{0};
  int found_{0}, heard_{0}, shown_{0};
  bool matched_{false};
  const char *problem_{""};
};
inline Session session;

// ---- Picture at the door ---------------------------------------------------------------
constexpr int picture_width = 240;
constexpr size_t picture_size = picture_width * picture_width * 2;  // RGB565, high byte first
constexpr size_t answer_size = picture_size + 1;                    // the first byte is the number of the picture

class Visitor {
 public:
  bool shown() const { return shown_; }
  bool fetching() const { return waiting_; }
  bool has_camera() const { return camera_; }
  // No camera was chosen in the options of the integration.
  bool without_camera() const { return without_camera_; }
  // nullptr until the first picture has arrived.
  uint8_t *picture() { return received_ ? picture_.data() : nullptr; }

  // "seconds,camera" from the integration.
  void begin(const std::string &info, uint32_t now) {
    if (closed_ && now - closed_at_ < peace_ms) return;
    int seconds = 0, camera = 0;
    if (std::sscanf(info.c_str(), "%d,%d", &seconds, &camera) != 2 || seconds < 5 || seconds > 300) return;
    end();
    duration_ = uint32_t(seconds) * 1000;
    without_camera_ = camera != 1;
    camera_ = !without_camera_ && picture_.reserve(picture_size);
    // The camera needs some seconds until its first picture.
    until_ = now + duration_ + (camera_ ? 10000 : 0);
    next_ = now;
    shown_ = true;
    closed_ = false;
  }
  // Touched: whoever has seen it wants to be left alone for a while.
  void dismiss(uint32_t now) {
    end();
    closed_ = true;
    closed_at_ = now;
  }
  // Somebody at this device wants to see the picture.
  void welcome() { closed_ = false; }
  void end() {
    shown_ = received_ = false;
    number_ = 0;
    picture_.release();
  }
  // Hardware: request(number) starts fetching the picture after that one, answer() returns 0
  // while busy, 1 with a picture at received(), otherwise -1. True if the display changes.
  template<class Hardware> bool tick(uint32_t now, Hardware &hw) {
    bool changed = false;
    if (waiting_) {
      const int answer = hw.answer();
      if (answer == 0) return expired(now);
      waiting_ = false;
      next_ = now + (answer > 0 ? 0 : 500);
      if (answer > 0 && shown_ && camera_) {
        const uint8_t *data = hw.received();
        number_ = data[0];
        std::memcpy(picture_.data(), data + 1, picture_size);
        if (!received_) until_ = now + duration_;
        changed = received_ = true;
      }
      hw.release();
    }
    if (!shown_) return changed;
    if (expired(now)) return true;
    if (camera_ && int32_t(now - next_) >= 0) {
      waiting_ = hw.request(number_);
      if (!waiting_) next_ = now + 200;
    }
    return changed;
  }

 private:
  static constexpr uint32_t peace_ms = 60000;

  // Also ends the view while a picture is on its way.
  bool expired(uint32_t now) {
    if (!shown_ || int32_t(now - until_) < 0) return false;
    end();
    return true;
  }

  akudiko_transfer::Buffer picture_;
  bool shown_{false}, camera_{false}, without_camera_{false}, received_{false}, waiting_{false}, closed_{false};
  uint32_t duration_{0}, until_{0}, next_{0}, closed_at_{0};
  uint8_t number_{0};
};
inline Visitor visitor;
inline akudiko_transfer::Target target;
}  // namespace akudiko_doorbell
