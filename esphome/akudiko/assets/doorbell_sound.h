#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <vector>

// Recognises a sound that was learnt before: the doorbell. Only the shape of the spectrum and the
// course of the loudness over time are kept and compared, no recording. How loud the sound is as a
// whole does not matter, and its parts may be a bit longer or shorter, because a gong strikes when
// the button is pressed and again when it is released. How much of that is usual shows when the
// sound is learnt.
namespace akudiko_doorbell {
constexpr size_t bands = 32;               // from 350 to 6500 Hz, each a bit wider than a semitone
constexpr size_t window = 512, hop = 1024; // samples at 16 kHz: two windows give one step of 64 ms
constexpr size_t longest = 40;             // steps of a pattern, 2.6 s; of longer melodies the beginning is enough
constexpr float step_seconds = 0.064f;

// One step of what the microphone hears.
struct Step {
  std::array<uint8_t, bands> shape{};  // vector of length 255, all zero if quiet
  uint8_t level{0};                    // loudness in half decibels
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
  // Takes off what is always there, like a fan, and separates the spectrum from the loudness.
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
    if (level > std::max(quietest, 2.0f * std::sqrt(background))) {
      for (size_t i = 0; i < bands; ++i) step.shape[i] = uint8_t(std::lround(clear[i] / level * 255.0f));
      step.level = uint8_t(std::clamp(40.0f * std::log10(level), 1.0f, 255.0f));
    }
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
// Stored and sent to other devices as it is.
struct Pattern {
  uint8_t length{0};      // steps, 0 = nothing learnt
  uint8_t limit{0};       // mean distance up to which a sound is the same, in 1/255
  // Differences that are usual, see Course; "loudness" is 0 in patterns of versions up to 0.7.10,
  // which only know the spectrum.
  uint8_t loudness{0};    // in tenths of a decibel
  uint8_t rhythm{0};      // in hundredths of a second
  uint8_t shortest{0}, longest{0};  // duration in percent of the pattern
  uint8_t usual{0};       // largest difference of the sounds that it was learnt from, in 1/255
  std::array<Step, akudiko_doorbell::longest> steps{};
  bool valid() const { return length >= 4 && length <= steps.size() && limit > 0; }
  bool complete() const { return loudness > 0; }
};
// How versions up to 0.7.10 have stored it.
struct EarlyPattern {
  uint8_t length{0}, limit{0};
  std::array<std::array<uint8_t, bands>, longest> shapes{};
  Pattern pattern() const {
    Pattern result;
    result.length = length;
    result.limit = limit;
    for (size_t i = 0; i < longest; ++i) result.steps[i].shape = shapes[i];
    return result;
  }
};
// Names the content of a pattern, 0 if there is none.
inline uint32_t mark(const Pattern &pattern) {
  if (!pattern.valid()) return 0;
  uint32_t result = 2166136261u;
  const auto *data = reinterpret_cast<const uint8_t *>(&pattern);
  for (size_t i = 0; i < sizeof(pattern); ++i) result = (result ^ data[i]) * 16777619u;
  return std::max<uint32_t>(1, result);
}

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

// Lays a pattern exactly over a sound that ends with the pattern or a bit later, and measures what
// the mean distance does not tell: whether the loudness takes the same course, and whether the
// parts follow each other in the same rhythm. Only steps that sound alike count for this, because
// voices and other sounds may lie over it.
class Course {
 public:
  static constexpr size_t most = longest * 19 / 10;     // steps of the sound

  float distance{1.0f};     // mean distance of the spectrum
  float loudness{0};        // decibels
  float rhythm{0};          // seconds
  float duration{1.0f};     // of the sound compared to the pattern
  bool clear{false};        // enough steps sound alike to say something about the course
  size_t begin{0}, end{0};  // steps of the sound

  // All of it in one value, 0 for the same sound.
  float difference() const {
    return distance + (clear ? 0.02f * loudness + 0.4f * rhythm + 0.4f * std::fabs(std::log(std::max(0.1f, duration))) : 0.3f);
  }
  // "until_end": the sound ends with the pattern.
  void measure(const Step *pattern, size_t length, const Step *sound, size_t count, bool until_end) {
    clear = false;
    distance = 1.0f;
    if (length == 0 || count == 0 || length > longest || count > most) return;
    for (size_t i = 0; i < length; ++i)
      for (size_t t = 0; t < count; ++t) {
        float best = i == 0 ? 0.0f : costs_[i - 1][t] + uneven;
        uint8_t from = 0;
        for (uint8_t back = 1; i > 0 && back <= 3 && back <= t; ++back) {
          const float cost = costs_[i - 1][t - back] + (back == 1 ? 0.0f : uneven);
          if (cost >= best) continue;
          best = cost;
          from = back;
        }
        costs_[i][t] = best + akudiko_doorbell::distance(pattern[i], sound[t]);
        steps_[i][t] = from;
      }
    end = count - 1;
    for (size_t t = 0; !until_end && t < count; ++t)
      if (costs_[length - 1][t] < costs_[length - 1][end]) end = t;
    distance = costs_[length - 1][end] / float(std::max<size_t>(1, loud_steps(pattern, length)));

    size_t loud = 0, alike = 0, t = end;
    for (size_t i = length; i-- > 0;) {
      if (!pattern[i].quiet()) {
        ++loud;
        if (!sound[t].quiet() && akudiko_doorbell::distance(pattern[i], sound[t]) < 0.3f)
          alike_[alike++] = {float(i), float(t), (float(sound[t].level) - float(pattern[i].level)) / 2.0f};
      }
      if (i > 0) t -= steps_[i][t];
    }
    begin = t;
    if (alike < 4 || float(alike) < 0.4f * float(loud)) return;
    clear = true;
    compare(alike);
  }

 private:
  static constexpr float uneven = 0.03f;
  struct Pair {
    float pattern, sound, louder;
  };

  void compare(size_t count) {
    const auto usual = [&](size_t place) {
      std::nth_element(values_.begin(), values_.begin() + place, values_.begin() + count);
      return values_[place];
    };
    for (size_t i = 0; i < count; ++i) values_[i] = alike_[i].louder;
    const float louder = usual(count / 2);
    float mean_pattern = 0, mean_sound = 0, square = 0, product = 0;
    for (size_t i = 0; i < count; ++i) {
      mean_pattern += alike_[i].pattern / count;
      mean_sound += alike_[i].sound / count;
    }
    for (size_t i = 0; i < count; ++i) {
      square += (alike_[i].pattern - mean_pattern) * (alike_[i].pattern - mean_pattern);
      product += (alike_[i].pattern - mean_pattern) * (alike_[i].sound - mean_sound);
    }
    duration = square > 0 ? product / square : 1.0f;
    // The largest fifth is left out, it may belong to another sound.
    const size_t most_of_them = std::max<size_t>(1, count * 8 / 10);
    for (size_t i = 0; i < count; ++i) values_[i] = std::fabs(alike_[i].louder - louder);
    usual(most_of_them - 1);
    loudness = 0;
    for (size_t i = 0; i < most_of_them; ++i) loudness += values_[i] / most_of_them;
    for (size_t i = 0; i < count; ++i)
      values_[i] = std::fabs(alike_[i].sound - mean_sound - duration * (alike_[i].pattern - mean_pattern)) * step_seconds;
    rhythm = usual(most_of_them - 1);
  }

  std::array<std::array<float, most>, longest> costs_{};
  std::array<std::array<uint8_t, most>, longest> steps_{};
  std::array<Pair, longest> alike_{};
  std::array<float, longest> values_{};
};

// ---- Learning ------------------------------------------------------------------------
// Collects sounds until five of them are the same and nothing else resembles them. Voices or a
// closing door in between are no problem: they are not repeated in the same way.
class Learner {
 public:
  static constexpr int needed = 5;
  explicit Learner(Course &course) : course_(course) {}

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
    float smallest = 0;
    for (size_t i = 0; i < count_; ++i) {
      int alike = 0;
      float sum = 0, stranger = 1.0f;
      for (size_t j = 0; j < count_; ++j) {
        if (distances_[i][j] <= same) {
          ++alike;
          sum += distances_[i][j];
        } else {
          stranger = std::min(stranger, distances_[i][j]);
        }
      }
      // The one in the middle of those that are the same becomes the pattern.
      if (alike < 2 || alike < found_ || (alike == found_ && sum >= smallest) || stranger < apart) continue;
      found_ = alike;
      smallest = sum;
      if (done()) keep(i, stranger);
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
  // All sounds that are the same tell how much the doorbell differs from one time to the other.
  void keep(size_t place, float stranger) {
    const Sound &sound = sounds_[place];
    float worst = 0, usual = 0, loudness = 0, rhythm = 0, shortest_one = 1.0f, longest_one = 1.0f;
    for (size_t i = 0; i < count_; ++i) {
      if (i == place || distances_[place][i] > same) continue;
      worst = std::max(worst, distances_[place][i]);
      course_.measure(sound.steps.data(), sound.length, sounds_[i].steps.data(), sounds_[i].length, false);
      usual = std::max(usual, course_.difference());
      if (!course_.clear) continue;
      loudness = std::max(loudness, course_.loudness);
      rhythm = std::max(rhythm, course_.rhythm);
      shortest_one = std::min(shortest_one, course_.duration);
      longest_one = std::max(longest_one, course_.duration);
    }
    const auto byte = [](float value) { return uint8_t(std::lround(std::clamp(value, 0.0f, 255.0f))); };
    pattern_.length = sound.length;
    pattern_.steps = sound.steps;
    pattern_.limit = byte(std::min(std::clamp(worst * 1.6f, 0.14f, 0.28f), stranger * 0.7f) * 255.0f);
    pattern_.usual = byte(usual * 255.0f);
    pattern_.loudness = byte(std::max(3.5f, loudness * 1.6f) * 10.0f);
    pattern_.rhythm = byte(std::max(0.25f, rhythm * 1.5f) * 100.0f);
    pattern_.shortest = byte(shortest_one * 85.0f - 5.0f);
    pattern_.longest = byte(longest_one * 115.0f + 5.0f);
  }

  Sound sound_;
  std::array<Sound, most> sounds_{};
  std::array<std::array<float, most>, most> distances_{};
  size_t count_{0};
  Matcher matcher_;
  Course &course_;
  Pattern pattern_;
  int pause_{0}, found_{0}, heard_{0};
  float difference_{1.0f};
  bool ready_{false};
};

// ---- Listening -----------------------------------------------------------------------
enum class Heard { nothing, unsure, certain };

// A sound that was taken for the doorbell by mistake.
struct Mistake {
  uint32_t number{0};   // the smallest one is the oldest, 0 = none
  Pattern sound;
};

class Listener {
 public:
  static constexpr size_t most_mistakes = 8;
  explicit Listener(Course &course) : course_(course) {}

  void use(const Pattern &pattern) {
    pattern_ = pattern;
    if (pattern_.valid()) matcher_.use(pattern_.steps.data(), pattern_.length);
    last_.length = 0;
    filled_ = 0;
    own_ = other_ = Matcher::far;
    sure_ = false;
    deciding_ = rest_ = recent_ = window_ = paused_ = 0;
  }
  const Pattern &pattern() const { return pattern_; }
  bool ready() const { return pattern_.valid(); }
  // Nobody rings that often, so it is another sound.
  bool paused() const { return paused_ > 0; }
  // "sensitivity" from 0 to 100, 50 is neutral. Not "nothing" once for each ringing.
  Heard feed(const Step &step, float sensitivity) {
    if (!ready()) return Heard::nothing;
    remember(step);
    const bool same = examine(matcher_.feed(step), 0.5f + sensitivity / 100.0f);
    if (paused_ > 0) --paused_;
    if (window_ > 0 && --window_ == 0) recent_ = 0;
    if (rest_ > 0) --rest_;
    // A sound that goes on counts only once.
    if (same && rest_ == 0 && paused_ == 0) deciding_ = moment;
    if (same) rest_ = int(8.0f / step_seconds);
    if (deciding_ == 0 || --deciding_ > 0) return Heard::nothing;
    return decide();
  }
  // Nobody listens any more for a while; what was heard so far has to be enough.
  Heard interrupted() {
    if (deciding_ == 0) return Heard::nothing;
    deciding_ = 0;
    return decide();
  }

  // The sound that was last taken for the doorbell.
  const Pattern &last() const { return last_; }
  // Whether a sound is so much like the doorbell that it would be missed later.
  bool too_alike(const Pattern &sound) {
    if (!ready() || !sound.length) return false;
    course_.measure(pattern_.steps.data(), pattern_.length, sound.steps.data(), sound.length, false);
    return course_.difference() < apart * usual();
  }
  std::array<Mistake, most_mistakes> &mistakes() { return mistakes_; }
  int count_mistakes() const {
    return std::count_if(mistakes_.begin(), mistakes_.end(), [](const Mistake &mistake) { return mistake.number > 0; });
  }

 private:
  static constexpr int most_rings = 4;        // within ten minutes, then half an hour of rest
  static constexpr int moment = 8;            // steps until it is decided what the sound was
  static constexpr float forgiving = 1.3f;    // for the spectrum, if the course is known as well
  static constexpr float close = 0.75f;       // part of the limit up to which there is no doubt
  static constexpr float certain = 1.5f;      // the same as a part of what is usual, if the course is known
  static constexpr float most_apart = 3.5f;   // largest difference as a part of what is usual
  static constexpr float advantage = 1.3f;    // a mistake has to be that much nearer than the doorbell
  static constexpr float apart = 2.0f;        // least difference of a mistake as a part of what is usual

  void remember(const Step &step) {
    if (filled_ == sound_.size()) std::move(sound_.begin() + 1, sound_.end(), sound_.begin());
    else ++filled_;
    sound_[filled_ - 1] = step;
  }
  Heard decide() {
    const bool mistaken = other_ < own_, sure = sure_;
    own_ = other_ = Matcher::far;
    sure_ = false;
    if (mistaken) return Heard::nothing;
    last_ = candidate_;
    if (recent_ == 0) window_ = int(600.0f / step_seconds);
    if (++recent_ > most_rings) {
      paused_ = int(1800.0f / step_seconds);
      recent_ = window_ = 0;
      return Heard::nothing;
    }
    return sure ? Heard::certain : Heard::unsure;
  }
  // Whether the pattern may have ended with the last step. Until it is decided, the best of some steps counts.
  bool examine(float distance, float forgiveness) {
    const float limit = pattern_.limit / 255.0f * forgiveness;
    if (distance > limit * (pattern_.complete() ? forgiving : 1.0f)) return false;
    course_.measure(pattern_.steps.data(), pattern_.length, sound_.data(), filled_, true);
    if (pattern_.complete() && course_.clear &&
        (course_.loudness > pattern_.loudness / 10.0f || course_.rhythm > pattern_.rhythm / 100.0f ||
         course_.duration < pattern_.shortest / 100.0f || course_.duration > pattern_.longest / 100.0f))
      return false;
    const float own = course_.difference();
    if (pattern_.complete() && own > most_apart * usual()) return false;
    if (paused_ > 0 || (rest_ > 1 && deciding_ == 0)) return true;
    sure_ = sure_ || (pattern_.complete() ? own <= certain * usual() : distance <= limit * close);
    if (own < own_) {
      own_ = own;
      candidate_.length = uint8_t(std::min(filled_ - course_.begin, candidate_.steps.size()));
      std::copy_n(sound_.begin() + course_.begin, candidate_.length, candidate_.steps.begin());
    }
    for (const Mistake &mistake : mistakes_) {
      if (mistake.number == 0) continue;
      course_.measure(mistake.sound.steps.data(), mistake.sound.length, sound_.data(), filled_, true);
      other_ = std::min(other_, course_.difference() * advantage);
    }
    return true;
  }
  float usual() const { return std::max(0.08f, pattern_.usual / 255.0f); }

  Course &course_;
  Pattern pattern_, candidate_, last_;
  Matcher matcher_;
  std::array<Mistake, most_mistakes> mistakes_{};
  std::array<Step, Course::most> sound_{};     // the last steps
  size_t filled_{0};
  float own_{Matcher::far}, other_{Matcher::far};
  bool sure_{false};
  int deciding_{0}, rest_{0}, recent_{0}, window_{0}, paused_{0};
};
}  // namespace akudiko_doorbell
