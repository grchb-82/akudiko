#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>
#include "doorbell.h"
#include "filter_playback.h"
#include "mic_test.h"
#include "phone_enrolling.h"
#include "training.h"

// Page "Filtertest" of the settings: records five sentences and shows how many of them the
// speech recognition has understood with each level of the noise filter. Drawing and
// network are elsewhere, the sentences come from the integration. Afterwards each level can
// be listened to, see filter_playback.h.
namespace akudiko_comparison {
constexpr const char *levels[] = {"AUS", "LEICHT", "MITTEL"};
constexpr int level_count = 3;
constexpr uint32_t recording_ms = 2600;
constexpr size_t filter_step = akudiko_mic_test::sample_rate / 100 * 2;
constexpr size_t recording_size = recording_ms * akudiko_mic_test::sample_rate / 1000 * 2;
// Fewer additional hits than this can be chance.
constexpr int clear_advantage = 2;

enum class Phase { closed, ready, loading, prepare, listen, saving, rejected, waiting, finished, failed };

class Session {
 public:
  akudiko_mic_test::Recorder recorder;
  Playback playback;

  Phase phase() const { return phase_; }
  bool active() const { return phase_ != Phase::closed; }
  // The page uses the microphone itself; the wake word detector has to rest.
  bool recording() const { return phase_ >= Phase::prepare && phase_ <= Phase::rejected; }
  int sentence_count() const { return int(sentences_.size()); }
  int number() const { return number_; }
  const std::string &sentence() const { return sentences_[number_]; }
  const std::string &sentence(int number) const { return sentences_[number]; }
  int compared() const { return compared_; }
  // Bytes of a sentence after the noise filter, which works in steps of 10 ms.
  size_t filtered_size(int number) const { return sizes_[number] / filter_step * filter_step; }
  int hits(int level) const { return hits_[level]; }
  const char *verdict() const { return akudiko_training::text_of(verdict_); }
  const char *problem() const { return problem_; }
  // Level that is clearly better than the current one, otherwise the current one.
  int suggestion(int current) const {
    const int best = int(std::max_element(hits_.begin(), hits_.end()) - hits_.begin());
    return hits_[best] >= hits_[current] + clear_advantage ? best : current;
  }

  void open(uint32_t now) {
    close();
    set(Phase::ready, now);
  }
  void close() {
    recorder.clear();
    playback.reset();
    sentences_.clear();
    phase_ = Phase::closed;
  }
  void fail(const char *problem, uint32_t now) {
    if (!active()) return;
    recorder.clear();
    playback.reset();
    problem_ = problem;
    set(Phase::failed, now);
  }
  // True if the integration has to be asked for the sentences.
  bool start(uint32_t now) {
    if (phase_ != Phase::ready && phase_ != Phase::finished) return false;
    playback.reset();
    sentences_.clear();
    sizes_.clear();
    number_ = compared_ = 0;
    hits_.fill(0);
    set(Phase::loading, now);
    return true;
  }
  // Touch on a level in the result; -1 is none.
  void listen(int level, uint32_t now) {
    if (phase_ == Phase::finished && level >= 0) playback.choose(level, int(sizes_.size()), now);
  }
  // "sentence;sentence;..."
  void receive(const std::string &list, uint32_t now) {
    if (phase_ != Phase::loading) return;
    for (size_t begin = 0; begin < list.size();) {
      const size_t end = std::min(list.find(';', begin), list.size());
      if (end > begin) sentences_.push_back(list.substr(begin, end - begin));
      begin = end + 1;
    }
    if (sentences_.empty()) fail("KEINE SÄTZE", now);
    else wait(3000, now);
  }
  // "compared;hits,hits,hits" for the levels, or "error".
  void result(const std::string &info, uint32_t now) {
    if (phase_ < Phase::prepare || phase_ > Phase::waiting) return;
    int compared;
    std::array<int, level_count> hits{};
    if (std::sscanf(info.c_str(), "%d;%d,%d,%d", &compared, &hits[0], &hits[1], &hits[2]) != 4) {
      fail("SPRACHDIENST", now);
      return;
    }
    const auto possible = [compared](int value) { return value >= 0 && value <= compared; };
    if (compared > sentence_count() || !std::all_of(hits.begin(), hits.end(), possible)) return;
    compared_ = compared;
    hits_ = hits;
    if (phase_ == Phase::waiting) set(compared_ == sentence_count() ? Phase::finished : Phase::waiting, now);
  }

  // Hardware: mic_running(), start_mic(), send(number, data, size), sent() with 0 while busy,
  // 1 for success and -1 for a failure. True if the display changes.
  template<class Hardware> bool tick(uint32_t now, Hardware &hw) {
    const Phase before = phase_;
    switch (phase_) {
      case Phase::loading:
        if (now - started_ >= 8000) fail("KEINE ANTWORT", now);
        break;
      case Phase::prepare:
        if (!hw.mic_running()) {
          if (now - started_ >= wait_ + 4000) fail("MIKROFON BELEGT", now);
          else hw.start_mic();
        } else if (now - started_ >= wait_) {
          if (recorder.prepare()) set(Phase::listen, now);
          else fail("SPEICHER VOLL", now);
        }
        break;
      case Phase::listen:
        if (now - started_ >= recording_ms) finish_recording(now, hw);
        break;
      case Phase::saving:
        if (const int result = hw.sent(); result < 0) fail("NICHT GESENDET", now);
        else if (result > 0) saved(now);
        break;
      case Phase::rejected:
        if (now - started_ >= 1800) wait(700, now);
        break;
      case Phase::waiting:
        if (now - started_ >= 70000) fail("KEINE ANTWORT", now);
        break;
      default: break;
    }
    return phase_ != before;
  }

 private:
  void set(Phase phase, uint32_t now) {
    phase_ = phase;
    started_ = now;
  }
  void wait(uint32_t duration, uint32_t now) {
    wait_ = duration;
    set(Phase::prepare, now);
  }
  template<class Hardware> void finish_recording(uint32_t now, Hardware &hw) {
    recorder.freeze();
    // The usual noise of the room belongs to this test, and some sentences are short.
    constexpr int with_noise = 3;
    constexpr size_t shortest = 3200;
    // A busy main loop ends the recording later.
    const size_t size = std::min(recorder.size(), recording_size);
    verdict_ = akudiko_training::examine(reinterpret_cast<const int16_t *>(recorder.data()), size / 2,
                                         with_noise, shortest).verdict;
    const bool good = verdict_ == akudiko_training::Verdict::good;
    // The whole recording: the noise filter needs the time before the sentence, as in a real request.
    const bool accepted = good && hw.send(number_, recorder.data(), size);
    recorder.clear();
    if (accepted) sizes_.push_back(size);
    if (!good) set(Phase::rejected, now);
    else if (accepted) set(Phase::saving, now);
    else fail("NICHT GESENDET", now);
  }
  void saved(uint32_t now) {
    if (number_ + 1 < sentence_count()) {
      ++number_;
      wait(2000, now);                // time to read the next sentence
    } else {
      set(compared_ == sentence_count() ? Phase::finished : Phase::waiting, now);
    }
  }

  Phase phase_{Phase::closed};
  uint32_t started_{0}, wait_{0};
  std::vector<std::string> sentences_;
  std::vector<size_t> sizes_;        // bytes of the recordings
  int number_{0}, compared_{0};
  std::array<int, level_count> hits_{};
  akudiko_training::Verdict verdict_{akudiko_training::Verdict::good};
  const char *problem_{""};
};
inline Session session;
}  // namespace akudiko_comparison

// Pages of the settings that record something or pair an iPhone.
namespace akudiko_recording_pages {
inline bool active() {
  return akudiko_training::session.active() || akudiko_comparison::session.active() || akudiko_phone::session.active() ||
         akudiko_doorbell::session.active();
}
// Microphone, speaker or antenna belong to the page; the wake word has to wait.
inline bool recording() {
  return akudiko_training::session.recording() || akudiko_comparison::session.recording() ||
         akudiko_comparison::session.playback.active() || akudiko_phone::session.uses_bluetooth() ||
         akudiko_doorbell::session.recording();
}
}  // namespace akudiko_recording_pages
