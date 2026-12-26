#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <string>
#include <vector>
#include "mic_test.h"

// Page "Anlernen" of the settings: recordings of "Hey Akudiko" for the training of its
// model, and a test of the finished model. Drawing and network are elsewhere.
namespace akudiko_training {
constexpr int takes = 20, takes_per_situation = 5, test_rounds = 10;
constexpr uint32_t recording_ms = 2600;
constexpr const char *situations[] = {"NAH, NORMAL", "3 METER ENTFERNT", "LEISE", "MIT GERÄUSCH"};
constexpr const char *advice[] = {"SPRICH NAH AM GERÄT", "GEH 3 METER WEG", "SPRICH JETZT LEISE", "MACH MUSIK AN"};

// ---- Checking one recording ------------------------------------------------------
enum class Verdict { good, silent, quiet, loud, cut };
struct Take {
  Verdict verdict{Verdict::silent};
  size_t begin{0}, end{0};      // samples that contain the word with a margin
};
inline const char *text_of(Verdict verdict) {
  switch (verdict) {
    case Verdict::good: return "GESPEICHERT";
    case Verdict::silent: return "NICHTS GEHÖRT";
    case Verdict::quiet: return "ZU LEISE";
    case Verdict::loud: return "ZU LAUT";
    default: return "ABGESCHNITTEN";
  }
}

// "shortest" in samples: less is only a noise.
inline Take examine(const int16_t *sound, size_t count, int situation, size_t shortest = 6400) {
  constexpr size_t frame = 320, margin = 4000;                    // 20 ms, 250 ms
  Take take;
  const size_t frames = count / frame;
  if (frames < 25) return take;
  double sum = 0;
  size_t clipped = 0;
  for (size_t i = 0; i < count; ++i) {
    sum += sound[i];
    clipped += sound[i] >= 32700 || sound[i] <= -32700;
  }
  const float offset = float(sum / count);
  std::vector<float> level(frames);
  for (size_t f = 0; f < frames; ++f) {
    float energy = 0;
    for (size_t i = f * frame; i < (f + 1) * frame; ++i) energy += (sound[i] - offset) * (sound[i] - offset);
    level[f] = std::sqrt(energy / frame);
  }
  auto sorted = level;
  std::sort(sorted.begin(), sorted.end());
  const float background = sorted[frames / 5], loudest = sorted[frames - 3];
  // Music in the background leaves less distance between word and pause.
  const float ratio = situation == 3 ? 1.6f : 3.0f;
  if (loudest < 60 || loudest < background * ratio) return take;
  const float threshold = std::max(background * std::sqrt(ratio), loudest * 0.12f);
  size_t first = 0, last = frames - 1;
  while (level[first] < threshold) ++first;
  while (level[last] < threshold) --last;
  take.begin = first * frame > margin ? first * frame - margin : 0;
  take.end = std::min(count, (last + 1) * frame + margin);
  const size_t length = (last + 1 - first) * frame;
  take.verdict = clipped > count / 500 ? Verdict::loud
                 : first < 3 || last + 4 > frames ? (situation == 3 ? Verdict::good : Verdict::cut)
                 : length < shortest ? Verdict::silent
                 : loudest < 180 ? Verdict::quiet : Verdict::good;
  return take;
}

// ---- Sequence ----------------------------------------------------------------------
enum class Phase { closed, loading, ready, prepare, listen, saving, rejected, finished, failed,
                   test_prepare, test_listen, test_done };
struct Person {
  std::string name;
  int count{0};
};

class Session {
 public:
  akudiko_mic_test::Recorder recorder;

  Phase phase() const { return phase_; }
  bool active() const { return phase_ != Phase::closed; }
  // The page uses the microphone itself; the wake word detector has to rest.
  bool recording() const { return phase_ >= Phase::prepare && phase_ <= Phase::rejected; }
  bool testing() const { return phase_ == Phase::test_prepare || phase_ == Phase::test_listen; }
  const std::vector<Person> &persons() const { return persons_; }
  int person() const { return person_; }
  int take() const { return take_; }
  int situation() const { return std::min(take_ / takes_per_situation, 3); }
  Verdict verdict() const { return verdict_; }
  const char *problem() const { return problem_; }
  int round() const { return round_; }
  int hits() const { return hits_; }
  // Seconds until the next recording if there is time to get ready for a new situation.
  int countdown(uint32_t now) const {
    return phase_ == Phase::prepare && wait_ > 3000 && now - started_ < wait_ ? int((wait_ - (now - started_) + 999) / 1000) : 0;
  }
  // Lower the threshold if the word was missed too often; "current" stays otherwise.
  float suggestion(float current) const {
    return hits_ >= 9 ? current : std::max(20.0f, current - (hits_ >= 6 ? 10.0f : 20.0f));
  }

  void open(uint32_t now) {
    close();
    set(Phase::loading, now);
  }
  void close() {
    recorder.clear();
    persons_.clear();
    person_ = take_ = round_ = hits_ = 0;
    phase_ = Phase::closed;
  }
  void fail(const char *problem, uint32_t now) {
    if (!active()) return;
    recorder.clear();
    problem_ = problem;
    set(Phase::failed, now);
  }
  // "name|number of recordings;..." from the integration, the nearest person first.
  void receive(const std::string &list, uint32_t now) {
    if (phase_ != Phase::loading) return;
    for (size_t begin = 0; begin < list.size();) {
      const size_t end = std::min(list.find(';', begin), list.size()), bar = list.find('|', begin);
      if (bar < end) persons_.push_back({list.substr(begin, bar - begin), std::atoi(list.c_str() + bar + 1)});
      begin = end + 1;
    }
    if (persons_.empty()) fail("KEINE PERSON", now);
    else set(Phase::ready, now);
  }
  void next_person() {
    if (phase_ == Phase::ready) person_ = (person_ + 1) % int(persons_.size());
  }
  void start(uint32_t now) {
    if (phase_ != Phase::ready && phase_ != Phase::finished) return;
    take_ = 0;
    wait(4000, now);
  }
  void start_test(uint32_t now) {
    if (phase_ != Phase::ready && phase_ != Phase::test_done) return;
    round_ = hits_ = 0;
    set(Phase::test_prepare, now);
  }
  // The detector has found "Hey Akudiko".
  void heard(uint32_t now) {
    if (phase_ != Phase::test_listen) return;
    ++hits_;
    next_round(now);
  }

  // Hardware: mic_running(), start_mic(), send(person, situation, data, size), sent() with
  // 0 while busy, 1 for success and -1 for a failure, detector_ready(). True if the display changes.
  template<class Hardware> bool tick(uint32_t now, Hardware &hw) {
    const Phase before = phase_;
    const int seconds = countdown(now);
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
        if (const int result = hw.sent(); result < 0) fail("NICHT GESPEICHERT", now);
        else if (result > 0) saved(now);
        break;
      case Phase::rejected:
        if (now - started_ >= 1800) wait(700, now);
        break;
      case Phase::test_prepare:
        if (hw.detector_ready()) set(Phase::test_listen, now);
        else if (now - started_ >= 10000) fail("MIKROFON BELEGT", now);
        break;
      case Phase::test_listen:
        if (now - started_ >= 3500) next_round(now);
        break;
      default: break;
    }
    return phase_ != before || countdown(now) != seconds;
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
    const auto *sound = reinterpret_cast<const int16_t *>(recorder.data());
    const Take take = examine(sound, recorder.size() / 2, situation());
    verdict_ = take.verdict;
    if (take.verdict != Verdict::good) {
      recorder.clear();
      set(Phase::rejected, now);
      return;
    }
    const bool accepted = hw.send(person_, situation(), recorder.data() + take.begin * 2, (take.end - take.begin) * 2);
    recorder.clear();
    if (accepted) set(Phase::saving, now);
    else fail("NICHT GESPEICHERT", now);
  }
  void saved(uint32_t now) {
    ++persons_[person_].count;
    if (++take_ == takes) set(Phase::finished, now);
    // Time to walk away or to switch on some music.
    else wait(take_ % takes_per_situation ? 900 : 9000, now);
  }
  void next_round(uint32_t now) {
    set(++round_ == test_rounds ? Phase::test_done : Phase::test_prepare, now);
  }

  Phase phase_{Phase::closed};
  uint32_t started_{0}, wait_{0};
  std::vector<Person> persons_;
  int person_{0}, take_{0}, round_{0}, hits_{0};
  Verdict verdict_{Verdict::good};
  const char *problem_{""};
};
inline Session session;
}  // namespace akudiko_training
