#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include "call_packet.h"
#include "high_pass.h"

// Level of the speech in a call: quiet voices are raised, peaks are lowered before they
// would be cut off. No hardware. Works on the frames of a call, see call_packet.h.
namespace akudiko_call {

constexpr size_t samples_per_frame = frame_size / 2;
constexpr float full_scale = 32767.0f;
constexpr float headroom = 0.9f;  // the ceiling lies about 1 dB below full scale
inline float ratio_from_db(float db) { return std::pow(10.0f, db / 20.0f); }

using Samples = std::array<float, samples_per_frame>;
inline void read_frame(const uint8_t *frame, Samples &samples) {
  std::array<int16_t, samples_per_frame> raw;
  std::memcpy(raw.data(), frame, frame_size);
  std::copy(raw.begin(), raw.end(), samples.begin());
}
inline void write_frame(const Samples &samples, uint8_t *frame) {
  std::array<int16_t, samples_per_frame> raw;
  for (size_t i = 0; i < samples_per_frame; ++i)
    raw[i] = static_cast<int16_t>(std::lround(std::max(-full_scale, std::min(full_scale, samples[i]))));
  std::memcpy(frame, raw.data(), frame_size);
}

// Lowers the volume shortly before a peak and raises it slowly afterwards. For this the
// sound is held back by one block of 5 ms. No sample exceeds the ceiling.
class Limiter {
 public:
  void reset() {
    held_.fill(0.0f);
    held_limit_ = edge_ = 1.0f;
  }
  void apply(Samples &samples, float ceiling) {
    for (size_t start = 0; start < samples_per_frame; start += block) {
      float peak = 0.0f;
      for (size_t i = 0; i < block; ++i) peak = std::max(peak, std::fabs(samples[start + i]));
      const float limit = peak > ceiling ? ceiling / peak : 1.0f;
      const float next_edge = std::min({held_limit_, limit, edge_ * recovery});
      for (size_t i = 0; i < block; ++i) {
        const float share = float(i + 1) / block;
        const float out = held_[i] * (edge_ + (next_edge - edge_) * share);
        held_[i] = samples[start + i];
        samples[start + i] = out;
      }
      held_limit_ = limit;
      edge_ = next_edge;
    }
  }

 private:
  static constexpr size_t block = 80;           // 5 ms
  static constexpr float recovery = 1.023f;     // 0.2 dB per block
  static_assert(samples_per_frame % block == 0);
  std::array<float, block> held_{};
  float held_limit_{1.0f}, edge_{1.0f};
};

// Speech of the own microphone. Its fixed gain in a call leaves room for loud voices,
// see call_db in mic_level.h; here every voice gets about the same loudness.
class SpokenLevel {
 public:
  void reset() {
    pause();
    gain_ = initial_gain;
    envelope_ = target / initial_gain;
    noise_ = most_noise;
  }
  // The talk button was released: forget the sound, but not how loud the person speaks.
  void pause() {
    filter_.reset();
    limiter_.reset();
  }
  float gain() const { return gain_; }

  void apply(uint8_t *frame) {
    std::array<int16_t, samples_per_frame> raw;
    std::memcpy(raw.data(), frame, frame_size);
    filter_.apply(raw.data(), raw.size());
    Samples samples;
    std::copy(raw.begin(), raw.end(), samples.begin());
    const float before = gain_;
    follow(samples);
    for (size_t i = 0; i < samples_per_frame; ++i)
      samples[i] *= before + (gain_ - before) * float(i + 1) / samples_per_frame;
    limiter_.apply(samples, headroom * full_scale);
    write_frame(samples, frame);
  }

 private:
  static constexpr float target = 5200.0f;         // loudness of the voice, about -16 dB
  static constexpr float initial_gain = 4.0f;      // 12 dB: as loud as with the usual gain
  static constexpr float least_gain = 0.5f, most_gain = 8.0f;
  static constexpr float least_speech = 60.0f, above_noise = 2.5f, most_noise = 150.0f;

  void follow(const Samples &samples) {
    float energy = 0.0f;
    for (const float sample : samples) energy += sample * sample;
    const float loudness = std::sqrt(energy / samples_per_frame);
    // The quietest sound of the last seconds counts as noise. It never changes the gain.
    noise_ = std::min({loudness, noise_ * 1.003f, most_noise});
    if (loudness < least_speech || loudness < above_noise * noise_) return;
    envelope_ += (loudness - envelope_) * (loudness > envelope_ ? 0.3f : 0.03f);
    const float wanted = std::max(least_gain, std::min(most_gain, target / envelope_));
    gain_ = wanted < gain_ ? std::max(wanted, gain_ * 0.9f) : std::min(wanted, gain_ * 1.02f);
  }

  akudiko_voice::HighPass filter_;
  Limiter limiter_;
  float gain_{initial_gain}, envelope_{target / initial_gain}, noise_{most_noise};
};

// Speech of the other device. Above 0 dB the speaker amplifies: peaks are lowered by the
// same amount before, so that the voice becomes louder without being cut off.
class HeardLevel {
 public:
  void reset() { limiter_.reset(); }
  void apply(uint8_t *frame, float speaker_db) {
    Samples samples;
    read_frame(frame, samples);
    limiter_.apply(samples, headroom * full_scale * ratio_from_db(-std::max(0.0f, speaker_db)));
    write_frame(samples, frame);
  }

 private:
  Limiter limiter_;
};

}  // namespace akudiko_call
