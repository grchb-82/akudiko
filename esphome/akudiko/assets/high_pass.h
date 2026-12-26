#pragma once
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>

// Removes what lies below the human voice: hum of mains devices, footsteps, constant offset.
namespace akudiko_voice {

// Second order Butterworth filter for 16-bit samples of one channel.
class HighPass {
 public:
  // The deepest male voices begin at about 85 Hz; their overtones carry the words.
  static constexpr float cutoff_hz = 90.0f, sample_rate = 16000.0f;

  HighPass() {
    const float k = std::tan(3.14159265f * cutoff_hz / sample_rate);
    const float scale = 1.0f / (1.0f + std::sqrt(2.0f) * k + k * k);
    input_ = scale;
    first_ = 2.0f * (k * k - 1.0f) * scale;
    second_ = (1.0f - std::sqrt(2.0f) * k + k * k) * scale;
  }
  void reset() { memory_[0] = memory_[1] = 0; }

  void apply(int16_t *samples, size_t count) {
    for (size_t i = 0; i < count; ++i) {
      const float in = samples[i], out = input_ * in + memory_[0];
      memory_[0] = -2.0f * input_ * in - first_ * out + memory_[1];
      memory_[1] = input_ * in - second_ * out;
      samples[i] = static_cast<int16_t>(std::lround(std::max(-32768.0f, std::min(32767.0f, out))));
    }
  }

 private:
  float input_, first_, second_;
  float memory_[2]{};
};
}  // namespace akudiko_voice
