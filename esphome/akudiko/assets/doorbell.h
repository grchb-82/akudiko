#pragma once
#include <new>
#include "doorbell_memory.h"
#include "doorbell_sound.h"
#include "doorbell_tone.h"
#include "transfer.h"

// The doorbell: page "Klingel anlernen" of the settings, and the picture of the camera when it
// rings. Recognition is in doorbell_sound.h, what is learnt in doorbell_memory.h, the sound in
// doorbell_tone.h; drawing and network are elsewhere.
namespace akudiko_doorbell {

// Needs 70 KB in the external memory.
struct Hearing {
  Ear ear;
  Course course;
  Listener listener{course};
  Learner learner{course};
  Memory memory{listener};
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

// While another device learns the doorbell, nobody shall react to it, nor count it as too often.
class Silence {
 public:
  void begin(uint32_t duration, uint32_t now) {
    begun_ = now;
    duration_ = std::min<uint32_t>(duration, 600000);
  }
  bool active(uint32_t now) {
    if (duration_ > 0 && now - begun_ >= duration_) duration_ = 0;
    return duration_ > 0;
  }

 private:
  uint32_t begun_{0}, duration_{0};
};
inline Silence silence;

// ---- Learning ------------------------------------------------------------------------
enum class Phase { closed, start, listen, offer, sending, finished, failed };
// Parts of the first view; a tap on the middle shows the next one that has something to say.
enum class Part { doorbell, own_pattern, mistakes };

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

  // Whether the recording is now the sound for the other devices, or could not be stored.
  bool stored() const { return stored_; }
  bool refused() const { return refused_; }

  void open() {
    phase_ = Phase::start;
    part_ = Part::doorbell;
  }
  Part part() const { return part_; }
  void next_part(const Memory *memory, int mistakes) {
    if (phase_ != Phase::start) return;
    const bool own = memory != nullptr && memory->has_own();
    if (part_ == Part::doorbell && own) part_ = Part::own_pattern;
    else if (part_ != Part::mistakes && mistakes > 0) part_ = Part::mistakes;
    else part_ = Part::doorbell;
  }
  void first_part() { part_ = Part::doorbell; }
  void close() {
    captured.release();
    phase_ = Phase::closed;
  }
  void fail(const char *problem) {
    if (!active()) return;
    captured.release();
    problem_ = problem;
    phase_ = Phase::failed;
  }
  // Answers to the question whether the recording shall be the sound for the other devices.
  bool accept(uint32_t now) {
    if (phase_ != Phase::offer) return false;
    invited_ = begun_ = refused_ = false;
    started_ = now;
    phase_ = Phase::sending;
    return true;
  }
  void decline() {
    if (phase_ == Phase::offer) finish(false);
  }
  // The integration waits for the recording.
  void invited() { invited_ = phase_ == Phase::sending; }
  void start(uint32_t now) {
    if (phase_ == Phase::closed || phase_ == Phase::listen) return;
    if (!prepare()) return fail("SPEICHER VOLL");
    hearing->learner.reset();
    found_ = heard_ = 0;
    matched_ = stored_ = refused_ = false;
    started_ = now;
    captured.start();
    phase_ = Phase::listen;
  }
  void feed(const Step &step, uint32_t now) {
    if (phase_ != Phase::listen) return;
    auto &learner = hearing->learner;
    learner.feed(step);
    const bool fresh = learner.heard() != heard_;
    if (fresh) {
      heard_ = learner.heard();
      matched_ = learner.found() > found_;
      found_ = learner.found();
      started_ = now;
    }
    captured.follow(step.quiet(), fresh && matched_, learner.difference());
    if (!learner.done()) return;
    captured.stop();
    phase_ = captured.ready() ? Phase::offer : Phase::finished;
  }
  // Hardware: send(data, size) starts sending the recording, sent() returns 0 while busy, 1 if it
  // was stored, otherwise -1. True if the display changes.
  template<class Hardware> bool tick(uint32_t now, Hardware &hw) {
    if (phase_ == Phase::listen && now - started_ >= patience) fail("ZEIT ABGELAUFEN");
    if (phase_ == Phase::sending) send(now, hw);
    const int state = int(phase_) * 1000 + (phase_ == Phase::listen ? heard_ * 10 + found_ : int(refused_));
    const bool changed = state != shown_;
    shown_ = state;
    return changed;
  }

 private:
  static constexpr uint32_t longest_transfer = 12000;

  template<class Hardware> void send(uint32_t now, Hardware &hw) {
    int result = 0;
    if (begun_) result = hw.sent();
    else if (invited_) begun_ = hw.send(captured.data(), captured.size());
    if (result > 0) return finish(true);
    if (result == 0 && now - started_ < longest_transfer) return;
    refused_ = true;
    phase_ = Phase::offer;
  }
  void finish(bool stored) {
    captured.release();
    stored_ = stored;
    refused_ = false;
    phase_ = Phase::finished;
  }

  Phase phase_{Phase::closed};
  Part part_{Part::doorbell};
  uint32_t started_{0};
  int found_{0}, heard_{0}, shown_{0};
  bool matched_{false}, invited_{false}, begun_{false}, stored_{false}, refused_{false};
  const char *problem_{""};
};
inline Session session;

// ---- Picture at the door ---------------------------------------------------------------
constexpr int picture_width = 240;
constexpr int whole_height = 144;                                   // at most; the frame needs the rest
constexpr size_t section_size = picture_width * picture_width * 2;  // RGB565, high byte first
constexpr size_t whole_size = picture_width * whole_height * 2;
// The first byte of an answer is the number of the picture; width and height of a whole one follow.
constexpr size_t answer_size(bool whole) { return whole ? whole_size + 3 : section_size + 1; }

class Visitor {
 public:
  bool shown() const { return shown_; }
  bool fetching() const { return waiting_; }
  bool has_camera() const { return camera_; }
  // No camera was chosen in the options of the integration.
  bool without_camera() const { return without_camera_; }
  // nullptr until the first picture has arrived.
  uint8_t *picture() { return received_ ? picture_.data() : nullptr; }
  // Whether this is the whole picture, otherwise a section that fills the display.
  bool whole() const { return width_ != 0; }
  int width() const { return width_; }
  int height() const { return height_; }

  // "seconds,camera,whole" from the integration; an older one only knows the section.
  void begin(const std::string &info, uint32_t now) {
    if (closed_ && now - closed_at_ < peace_ms) return;
    int seconds = 0, camera = 0, whole = 0;
    if (std::sscanf(info.c_str(), "%d,%d,%d", &seconds, &camera, &whole) < 2 || seconds < 5 || seconds > 300) return;
    if (received_ && camera == 1 && both_ == (whole == 1)) {
      // Rung again: the picture stays, only longer.
      until_ = now + duration_;
      return;
    }
    end();
    both_ = wanted_whole_ = whole == 1;
    duration_ = uint32_t(seconds) * 1000;
    without_camera_ = camera != 1;
    camera_ = !without_camera_ && picture_.reserve(section_size);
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
  // Changes between the whole picture and the section; false if there is no choice.
  bool change(uint32_t now) {
    if (!both_ || !picture()) return false;
    wanted_whole_ = !wanted_whole_;
    // The picture on the display stays until the other one has arrived.
    number_ = 0;
    next_ = now;
    return true;
  }
  // Somebody at this device wants to see the picture.
  void welcome() { closed_ = false; }
  void end() {
    shown_ = received_ = false;
    number_ = 0;
    width_ = height_ = 0;
    picture_.release();
  }
  // Hardware: request(number, whole) starts fetching the picture after that one, answer() returns 0
  // while busy, 1 with a picture at received(), otherwise -1. True if the display changes.
  template<class Hardware> bool tick(uint32_t now, Hardware &hw) {
    bool changed = false;
    if (waiting_) {
      const int answer = hw.answer();
      if (answer == 0) return expired(now);
      waiting_ = false;
      next_ = now + (answer > 0 ? 0 : 500);
      if (answer > 0 && shown_ && camera_ && asked_whole_ == wanted_whole_ && take(hw.received())) {
        if (!received_) until_ = now + duration_;
        changed = received_ = true;
      }
      hw.release();
    }
    if (!shown_) return changed;
    if (expired(now)) return true;
    if (camera_ && int32_t(now - next_) >= 0) {
      asked_whole_ = wanted_whole_;
      waiting_ = hw.request(number_, asked_whole_);
      if (!waiting_) next_ = now + 200;
    }
    return changed;
  }

 private:
  static constexpr uint32_t peace_ms = 60000;

  bool take(const uint8_t *data) {
    const int width = asked_whole_ ? data[1] : 0, height = asked_whole_ ? data[2] : 0;
    if (asked_whole_ && (width < 1 || width > picture_width || height < 1 || height > whole_height)) return false;
    number_ = data[0];
    width_ = width;
    height_ = height;
    std::memcpy(picture_.data(), data + (asked_whole_ ? 3 : 1), asked_whole_ ? whole_size : section_size);
    return true;
  }
  // Also ends the view while a picture is on its way.
  bool expired(uint32_t now) {
    if (!shown_ || int32_t(now - until_) < 0) return false;
    end();
    return true;
  }

  akudiko_transfer::Buffer picture_;
  bool shown_{false}, camera_{false}, without_camera_{false}, received_{false}, waiting_{false}, closed_{false};
  bool both_{false}, wanted_whole_{false}, asked_whole_{false};
  uint32_t duration_{0}, until_{0}, next_{0}, closed_at_{0};
  uint8_t number_{0};
  int width_{0}, height_{0};      // of the whole picture, 0 with a section
};
inline Visitor visitor;

// Somebody says that it was not the doorbell. The devices that have reported it keep the sound as
// a counterexample, and the integration passes on their answer.
class Objection {
 public:
  bool shown() const { return shown_; }
  // "k": kept, "a": too much like the doorbell, "n": nobody has heard anything; 0 until there is an answer.
  char answer() const { return answer_; }
  void ask(uint32_t now) {
    shown_ = true;
    answer_ = 0;
    until_ = now + 6000;
  }
  void answered(char answer, uint32_t now) {
    if (!shown_) return;
    answer_ = answer;
    until_ = now + 3000;
  }
  void close() { shown_ = false; }
  // True if the display changes.
  bool tick(uint32_t now) {
    const char before = drawn_;
    if (shown_ && int32_t(now - until_) >= 0) {
      // Without an answer nothing has been kept.
      if (answer_ != 0) shown_ = false;
      else answered('n', now);
    }
    drawn_ = !shown_ ? 0 : answer_ ? answer_ : '?';
    return drawn_ != before;
  }

 private:
  bool shown_{false};
  char answer_{0}, drawn_{0};
  uint32_t until_{0};
};
inline Objection objection;
inline Courier courier;
inline akudiko_transfer::Target target, recording_target, pattern_target;
}  // namespace akudiko_doorbell
