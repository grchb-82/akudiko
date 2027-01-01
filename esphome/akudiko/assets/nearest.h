#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <mutex>

// Two AKUDIKOs in one room: the nearer one answers the wake word. Each of them measures how loud
// it has heard the word, and the integration compares both values. Only numbers leave the device.
namespace akudiko_nearest {

// Loudness of the last seconds in blocks of 50 ms.
class Loudness {
 public:
  // Measures only while there is a second device in the room.
  void listen(bool on) {
    if (on != listening_) clear();
    listening_ = on;
  }
  // Called by the microphone with 16-bit samples at 16 kHz.
  void append(const uint8_t *data, size_t bytes) {
    if (!listening_ || data == nullptr) return;
    std::lock_guard<std::mutex> lock(mutex_);
    for (size_t i = 0; i + 1 < bytes; i += 2) {
      const int32_t sample = int16_t(uint16_t(data[i]) | uint16_t(data[i + 1]) << 8);
      sum_ += sample;
      squares_ += int64_t(sample) * sample;
      if (++samples_ < block_samples) continue;
      const double mean = double(sum_) / samples_;
      blocks_[count_++ % size] = float(std::max(0.0, double(squares_) / samples_ - mean * mean));
      sum_ = squares_ = samples_ = 0;
    }
  }
  // Another gain of the microphone makes the older blocks useless.
  void clear() {
    std::lock_guard<std::mutex> lock(mutex_);
    count_ = 0;
    sum_ = squares_ = samples_ = 0;
  }
  // Level of the word just heard in dB, without the noise before it and without the gain of this
  // microphone; NAN if it is unknown.
  float level(int gain_db) {
    std::lock_guard<std::mutex> lock(mutex_);
    const size_t known = std::min<size_t>(count_, size);
    if (gain_db < 0 || known < word) return NAN;
    std::array<float, size> recent{}, before{};
    for (size_t i = 0; i < word; ++i) recent[i] = blocks_[(count_ - 1 - i) % size];
    const size_t older = known - word;
    for (size_t i = 0; i < older; ++i) before[i] = blocks_[(count_ - 1 - word - i) % size];
    std::sort(recent.begin(), recent.begin() + word, [](float a, float b) { return a > b; });
    std::sort(before.begin(), before.begin() + older);
    // The quieter half of the time before is the noise. Without it the quietest moments within the word count.
    const float noise = older >= enough ? mean(before.data(), older / 2) : mean(recent.data() + word - quiet, quiet);
    return 10.0f * std::log10(std::max(1.0f, mean(recent.data(), loud) - noise)) - gain_db;
  }

 private:
  static constexpr uint32_t block_samples = 800;
  static constexpr size_t size = 60;     // 3 s
  static constexpr size_t word = 28;     // the last 1.4 s contain the word
  static constexpr size_t loud = 8;      // its loudest blocks count
  static constexpr size_t quiet = 4, enough = 10;
  static float mean(const float *values, size_t count) {
    float sum = 0;
    for (size_t i = 0; i < count; ++i) sum += values[i];
    return sum / count;
  }

  std::atomic<bool> listening_{false};
  std::mutex mutex_;
  std::array<float, size> blocks_{};
  size_t count_{0};
  int64_t sum_{0}, squares_{0};
  uint32_t samples_{0};
};
inline Loudness loudness;

// Who answers. Without a decision in time the device answers itself; Home Assistant then refuses the second request.
class Choice {
 public:
  void ask() { decided_ = false; here_ = true; }
  void tell(bool here) {
    if (decided_) return;
    decided_ = true;
    here_ = here;
  }
  bool decided() const { return decided_; }
  bool here() const { return here_; }

 private:
  bool decided_{true}, here_{true};
};
inline Choice choice;
}  // namespace akudiko_nearest
