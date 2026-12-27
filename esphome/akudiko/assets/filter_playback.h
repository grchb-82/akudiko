#pragma once
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include "mic_test.h"

// Page "Filtertest": plays a recorded sentence as the speech recognition has got it with one
// level of the noise filter. The integration calculates the sound; it is fetched for every
// playback and not kept. Drawing and network are elsewhere.
namespace akudiko_comparison {
class Playback {
 public:
  bool active() const { return step_ != Step::idle; }
  bool sounding() const { return step_ == Step::playing; }
  int level() const { return level_; }          // the last one, -1 = none
  int number() const { return number_; }
  const char *problem() const { return problem_; }

  void reset() {
    step_ = Step::idle;
    level_ = -1;
    number_ = 0;
    problem_ = "";
  }
  // Another level plays the same sentence, so that they can be compared; the same one plays the next.
  void choose(int level, int sentences, uint32_t now) {
    if (active() || sentences < 1) return;
    if (level == level_) number_ = (number_ + 1) % sentences;
    level_ = level;
    problem_ = "";
    set(Step::request, now);
  }

  // Hardware: request(level, number), received() with 0 while busy, 1 for success and -1 for a
  // failure, sound(), sound_size(), muted(), audio_taken() by others, audio_free(),
  // begin_sound(), play(data, size), finish_sound() and sound_ended().
  // True if the display changes.
  template<class Hardware> bool tick(uint32_t now, Hardware &hw) {
    const Step before = step_;
    switch (step_) {
      case Step::request:
        if (hw.muted()) end("LAUTSPRECHER STUMM");
        else if (hw.request(level_, number_)) set(Step::fetch, now);
        else end("NICHT GELADEN");
        break;
      case Step::fetch:
        if (const int result = hw.received(); result < 0) {
          end("NICHT GELADEN");
        } else if (result > 0) {
          akudiko_mic_level::Statistics statistics;
          statistics.add(hw.sound(), hw.sound_size());
          loudness_ = akudiko_mic_test::PlaybackLevel::from(statistics);
          set(Step::prepare, now);
        }
        break;
      case Step::prepare:
        if (hw.audio_free()) {
          hw.begin_sound();
          offset_ = 0;
          set(Step::playing, now);
        } else if (now - started_ >= 3000) {
          end("LAUTSPRECHER BELEGT");
        }
        break;
      case Step::playing:
        if (hw.audio_taken()) end("");
        else if (now - started_ >= 8000) end("WIEDERGABE GESTÖRT");
        else if (offset_ < hw.sound_size()) play(hw);
        else if (hw.sound_ended()) end("");
        break;
      default: break;
    }
    return step_ != before;
  }

 private:
  enum class Step { idle, request, fetch, prepare, playing };

  void set(Step step, uint32_t now) {
    step_ = step;
    started_ = now;
  }
  void end(const char *problem) {
    step_ = Step::idle;
    problem_ = problem;
    if (*problem) level_ = -1;       // the next touch plays the same sentence
  }
  // The speaker takes as much as it has room for.
  template<class Hardware> void play(Hardware &hw) {
    std::array<uint8_t, 1024> chunk;
    const size_t size = std::min(chunk.size(), hw.sound_size() - offset_);
    loudness_.render(hw.sound() + offset_, chunk.data(), size);
    offset_ += hw.play(chunk.data(), size);
    if (offset_ >= hw.sound_size()) hw.finish_sound();
  }

  Step step_{Step::idle};
  uint32_t started_{0};
  int level_{-1}, number_{0};
  size_t offset_{0};
  const char *problem_{""};
  akudiko_mic_test::PlaybackLevel loudness_;
};
}  // namespace akudiko_comparison
