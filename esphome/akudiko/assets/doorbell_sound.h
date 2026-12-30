#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <vector>

// Recognises a sound that was learnt before: the doorbell. Only the shape of the spectrum over
// time is kept and compared, no recording. Loudness does not matter, and the parts of
// the sound may be a bit longer or shorter, because a gong strikes when the button is pressed
// and again when it is released.
namespace akudiko_doorbell {
constexpr size_t bands = 32;               // from 350 to 6500 Hz, each a bit wider than a semitone
constexpr size_t window = 512, hop = 1024; // samples at 16 kHz: two windows give one step of 64 ms
constexpr size_t longest = 40;             // steps of a pattern, 2.6 s; of longer melodies the beginning is enough
constexpr float step_seconds = 0.064f;

// One step of what the microphone hears.
struct Step {
  std::array<uint8_t, bands> shape{};  // vector of length 255, all zero if quiet
  bool quiet() const {
    return std::all_of(shape.begin(), shape.end(), [](uint8_t value) { return value == 0; });
  }
};
// 0 for the same spectrum, 1 for nothing in common. What is alike in all bands does not count:
// rustling and voices would resemble each other, although they have no tone in common.
inline float distance(const Step &a, const Step &b) {
  int product = 0, sum_a = 0, sum_b = 0;
  for (size_t i = 0; i < bands; ++i) {
    product += int(a.shape[i]) * b.shape[i];
    sum_a += a.shape[i];
    sum_b += b.shape[i];
  }
  if (sum_a == 0 || sum_b == 0) return sum_a == sum_b ? 0.0f : 1.0f;
  constexpr float square = 255.0f * 255.0f;
  const float spread_a = square - float(sum_a) * sum_a / bands, spread_b = square - float(sum_b) * sum_b / bands;
  if (spread_a < 0.05f * square || spread_b < 0.05f * square) return 1.0f;
  return std::clamp(1.0f - (float(product) - float(sum_a) * sum_b / bands) / std::sqrt(spread_a * spread_b), 0.0f, 1.0f);
}
inline size_t loud_steps(const Step *steps, size_t length) {
  return std::count_if(steps, steps + length, [](const Step &step) { return !step.quiet(); });
}

// ---- Spectrum ----------------------------------------------------------------------
// append() runs on the task of the microphone, next() in the main loop.
class Ear {
 public:
  std::atomic<bool> open{false};

  void append(const uint8_t *data, size_t bytes) {
    if (!open.load()) {
      filled_ = 0;
      return;
    }
    for (size_t i = 0; i + 1 < bytes; i += 2) {
      int16_t sample;
      std::memcpy(&sample, data + i, sizeof(sample));
      samples_[filled_++] = sample;
      if (filled_ < window) continue;
      filled_ = 0;
      spectrum();
      if (++windows_ * window < hop) continue;
      windows_ = 0;
      finish();
    }
  }
  bool next(Step &step) {
    const size_t read = read_.load();
    if (read == write_.load()) return false;
    step = queue_[read % queue_.size()];
    read_ = read + 1;
    return true;
  }

 private:
  static constexpr float quietest = 25.0f;  // of 32768

  // Fourier transform with a Hann window; adds up the amplitude of each band.
  void spectrum() {
    if (!prepared_) prepare();
    float mean = 0;
    for (const float sample : samples_) mean += sample;
    mean /= window;
    for (size_t i = 0; i < window; ++i) {
      const size_t j = reversed_[i];
      real_[i] = (samples_[j] - mean) * 0.5f * (1.0f - cosine_[j]);
      imaginary_[i] = 0;
    }
    for (size_t half = 1; half < window; half *= 2) {
      const size_t stride = window / (2 * half);
      for (size_t start = 0; start < window; start += 2 * half)
        for (size_t k = 0; k < half; ++k) {
          const float c = cosine_[k * stride], s = -sine_[k * stride];
          const size_t a = start + k, b = a + half;
          const float x = real_[b] * c - imaginary_[b] * s, y = real_[b] * s + imaginary_[b] * c;
          real_[b] = real_[a] - x;
          imaginary_[b] = imaginary_[a] - y;
          real_[a] += x;
          imaginary_[a] += y;
        }
    }
    for (size_t band = 0; band < bands; ++band) {
      float energy = 0;
      for (size_t bin = edges_[band]; bin < edges_[band + 1]; ++bin)
        energy += real_[bin] * real_[bin] + imaginary_[bin] * imaginary_[bin];
      amplitudes_[band] += std::sqrt(energy) * (4.0f / window) * float(window) / hop;
    }
  }
  // Takes off what is always there, like a fan, and forgets the loudness.
  void finish() {
    Step step;
    std::array<float, bands> clear;
    float square = 0, background = 0;
    for (size_t i = 0; i < bands; ++i) {
      const float value = amplitudes_[i];
      clear[i] = std::max(0.0f, value - 1.5f * background_[i]);
      square += clear[i] * clear[i];
      background += background_[i] * background_[i];
      background_[i] += (value < background_[i] ? 0.3f : 0.01f) * (value - background_[i]);
      amplitudes_[i] = 0;
    }
    const float level = std::sqrt(square);
    if (level > std::max(quietest, 2.0f * std::sqrt(background)))
      for (size_t i = 0; i < bands; ++i) step.shape[i] = uint8_t(std::lround(clear[i] / level * 255.0f));
    const size_t write = write_.load();
    if (write - read_.load() >= queue_.size()) return;  // the main loop is blocked
    queue_[write % queue_.size()] = step;
    write_ = write + 1;
  }
  void prepare() {
    prepared_ = true;
    for (size_t i = 0; i < window; ++i) {
      cosine_[i] = std::cos(6.2831853f * i / window);
      sine_[i] = std::sin(6.2831853f * i / window);
      size_t turned = 0;
      for (size_t bit = 1; bit < window; bit *= 2) turned = turned * 2 + (i & bit ? 1 : 0);
      reversed_[i] = uint16_t(turned);
    }
    for (size_t i = 0; i <= bands; ++i) {
      const float hertz = 350.0f * std::pow(6500.0f / 350.0f, float(i) / bands);
      edges_[i] = uint16_t(std::lround(hertz * window / 16000.0f));
      if (i > 0) edges_[i] = std::max<uint16_t>(edges_[i], edges_[i - 1] + 1);
    }
  }

  std::array<float, window> samples_{}, real_{}, imaginary_{}, cosine_{}, sine_{};
  std::array<uint16_t, window> reversed_{};
  std::array<uint16_t, bands + 1> edges_{};
  std::array<float, bands> amplitudes_{}, background_{};
  size_t filled_{0}, windows_{0};
  bool prepared_{false};
  std::array<Step, 32> queue_{};
  std::atomic<size_t> read_{0}, write_{0};
};

// ---- Comparison ----------------------------------------------------------------------
// Stored on the device as it is.
struct Pattern {
  uint8_t length{0};  // steps, 0 = nothing learnt
  uint8_t limit{0};   // mean distance up to which a sound is the same, in 1/255
  std::array<Step, longest> steps{};
  bool valid() const { return length >= 4 && length <= longest && limit > 0; }
};

// Follows the pattern through the sound, whenever it begins (dynamic time warping).
class Matcher {
 public:
  void use(const Step *steps, size_t length) {
    steps_ = steps;
    length_ = length;
    // Pauses always resemble each other and must not make a pattern look alike.
    loud_ = std::max<size_t>(1, loud_steps(steps, length));
    time_ = 0;
    for (auto &column : columns_) column.fill({far, 0});
  }
  // Mean distance if the pattern may have ended with this step, otherwise "far".
  float feed(const Step &heard) {
    ++time_;
    auto &now = columns_[time_ % depth];
    now[0] = {distance(steps_[0], heard), time_};
    for (size_t i = 1; i < length_; ++i) {
      // The next step of the pattern follows at the same time, or up to three steps later.
      Path best = now[i - 1];
      best.cost += uneven;
      for (uint32_t back = 1; back < depth; ++back) {
        Path path = columns_[(time_ + depth - back) % depth][i - 1];
        if (back != 1) path.cost += uneven;
        if (path.cost < best.cost) best = path;
      }
      now[i] = {best.cost + distance(steps_[i], heard), best.begin};
    }
    const Path &end = now[length_ - 1];
    const float duration = float(time_ - end.begin + 1) / float(length_);
    return end.cost < far && duration > 0.6f && duration < 1.9f ? end.cost / float(loud_) : far;
  }
  static constexpr float far = 1e6f;

 private:
  static constexpr uint32_t depth = 4;
  static constexpr float uneven = 0.03f;
  struct Path {
    float cost;
    uint32_t begin;
  };
  const Step *steps_{nullptr};
  size_t length_{0}, loud_{1};
  uint32_t time_{0};
  std::array<std::array<Path, longest>, depth> columns_{};
};

// ---- Learning ------------------------------------------------------------------------
// Collects sounds until five of them are the same and nothing else resembles them. Voices or a
// closing door in between are no problem: they are not repeated in the same way.
class Learner {
 public:
  static constexpr int needed = 5;

  // Not by assigning a new object, which would be too large for the stack.
  void reset() {
    sound_.length = 0;
    count_ = 0;
    pattern_.length = 0;
    pause_ = found_ = heard_ = 0;
    difference_ = 1.0f;
    ready_ = false;
  }
  int found() const { return found_; }
  // Sounds since the start, also those that do not count.
  int heard() const { return heard_; }
  bool done() const { return found_ >= needed; }
  // Largest distance of the last sound to those that are the same; 1 if there was none.
  float difference() const { return difference_; }
  const Pattern &pattern() const { return pattern_; }

  void feed(const Step &step) {
    if (done()) return;
    const bool quiet = step.quiet();
    pause_ = quiet ? pause_ + 1 : 0;
    if (sound_.length == 0) {
      // Of a sound that is too long only the beginning counts, the rest is skipped.
      if (quiet) ready_ = ready_ || pause_ >= 4;
      else if (ready_) sound_.steps[sound_.length++] = step;
      return;
    }
    sound_.steps[sound_.length++] = step;
    if (pause_ < 8 && sound_.length < longest) return;
    ready_ = pause_ >= 4;
    while (sound_.steps[sound_.length - 1].quiet()) --sound_.length;
    // Clicks and single syllables are too short to be told apart.
    if (loud_steps(sound_.steps.data(), sound_.length) >= shortest) examine();
    sound_.length = 0;
  }

 private:
  static constexpr size_t shortest = 6;    // loud steps, 0.4 s
  static constexpr size_t most = 12;       // sounds that are remembered
  static constexpr float same = 0.22f;     // distance up to which two sounds are the same
  static constexpr float apart = 0.35f;    // least distance of all other sounds

  struct Sound {
    uint8_t length{0};
    std::array<Step, longest> steps{};
  };

  // Smallest distance at which one sound contains the other.
  float compare(const Sound &pattern, const Sound &sound) {
    matcher_.use(pattern.steps.data(), pattern.length);
    float best = Matcher::far;
    for (size_t i = 0; i < sound.length; ++i) best = std::min(best, matcher_.feed(sound.steps[i]));
    return best;
  }
  void examine() {
    ++heard_;
    const size_t place = count_ < most ? count_++ : least_useful();
    sounds_[place] = sound_;
    for (size_t i = 0; i < count_; ++i)
      distances_[i][place] = distances_[place][i] =
          i == place ? 0.0f : std::max(compare(sounds_[i], sound_), compare(sound_, sounds_[i]));
    difference_ = 0;
    for (size_t i = 0; i < count_; ++i)
      if (i != place && distances_[place][i] <= same) difference_ = std::max(difference_, distances_[place][i]);
    if (difference_ == 0) difference_ = 1.0f;
    found_ = 1;
    for (size_t i = 0; i < count_; ++i) {
      int alike = 0;
      float worst = 0, stranger = 1.0f;
      for (size_t j = 0; j < count_; ++j) {
        if (distances_[i][j] <= same) {
          ++alike;
          worst = std::max(worst, distances_[i][j]);
        } else {
          stranger = std::min(stranger, distances_[i][j]);
        }
      }
      if (alike <= found_ || stranger < apart) continue;
      found_ = alike;
      keep(sounds_[i], worst, stranger);
    }
  }
  // The oldest sound among those with the fewest others that are the same.
  size_t least_useful() const {
    size_t result = 0;
    int fewest = most + 1;
    for (size_t i = 0; i < count_; ++i) {
      const auto &row = distances_[i];
      const int alike = std::count_if(row.begin(), row.begin() + count_, [](float value) { return value <= same; });
      if (alike >= fewest) continue;
      fewest = alike;
      result = i;
    }
    return result;
  }
  void keep(const Sound &sound, float worst, float stranger) {
    pattern_.length = sound.length;
    pattern_.steps = sound.steps;
    const float limit = std::min(std::clamp(worst * 1.6f, 0.14f, 0.28f), stranger * 0.7f);
    pattern_.limit = uint8_t(std::lround(limit * 255.0f));
  }

  Sound sound_;
  std::array<Sound, most> sounds_{};
  std::array<std::array<float, most>, most> distances_{};
  size_t count_{0};
  Matcher matcher_;
  Pattern pattern_;
  int pause_{0}, found_{0}, heard_{0};
  float difference_{1.0f};
  bool ready_{false};
};

// ---- Listening -----------------------------------------------------------------------
class Listener {
 public:
  void use(const Pattern &pattern) {
    pattern_ = pattern;
    if (pattern_.valid()) matcher_.use(pattern_.steps.data(), pattern_.length);
    rest_ = recent_ = window_ = paused_ = 0;
  }
  bool ready() const { return pattern_.valid(); }
  // Nobody rings that often, so it is another sound.
  bool paused() const { return paused_ > 0; }
  // "sensitivity" from 0 to 100, 50 is neutral. True once for each ringing.
  bool feed(const Step &step, float sensitivity) {
    if (!ready()) return false;
    const bool same = matcher_.feed(step) <= pattern_.limit / 255.0f * (0.5f + sensitivity / 100.0f);
    if (paused_ > 0) --paused_;
    if (window_ > 0 && --window_ == 0) recent_ = 0;
    const bool rests = rest_ > 0;
    if (rests) --rest_;
    if (!same) return false;
    // A sound that goes on counts only once.
    rest_ = int(8.0f / step_seconds);
    if (rests || paused_ > 0) return false;
    if (recent_ == 0) window_ = int(600.0f / step_seconds);
    if (++recent_ > most_rings) {
      paused_ = int(1800.0f / step_seconds);
      recent_ = window_ = 0;
      return false;
    }
    return true;
  }

 private:
  static constexpr int most_rings = 4;   // within ten minutes, then half an hour of rest

  Pattern pattern_;
  Matcher matcher_;
  int rest_{0}, recent_{0}, window_{0}, paused_{0};
};
}  // namespace akudiko_doorbell
