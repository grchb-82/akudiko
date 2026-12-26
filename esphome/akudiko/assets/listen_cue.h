#pragma once

// Timing of the readiness tone. The microphone opens while the tone still sounds,
// so that it is running when the tone ends and nobody has to wait before speaking.
#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace akudiko_cue {
// The recording contains at most this much of the tone. Home Assistant would
// otherwise take a long tone for speech and the pause after it for the end.
constexpr uint32_t most_overlap_ms = 250;

inline uint32_t little_endian(const uint8_t *data) {
  return data[0] | data[1] << 8 | data[2] << 16 | uint32_t(data[3]) << 24;
}

// Length of a WAV file; 0 if it is another format or damaged.
inline uint32_t duration_ms(const uint8_t *data, size_t size) {
  if (data == nullptr || size < 12 || std::memcmp(data, "RIFF", 4) != 0 || std::memcmp(data + 8, "WAVE", 4) != 0)
    return 0;
  uint32_t bytes_per_second = 0;
  for (size_t at = 12; size - at >= 8;) {
    const uint8_t *content = data + at + 8;
    const size_t rest = size - at - 8, length = little_endian(data + at + 4);
    if (std::memcmp(data + at, "fmt ", 4) == 0 && rest >= 16) bytes_per_second = little_endian(content + 8);
    if (std::memcmp(data + at, "data", 4) == 0)
      return bytes_per_second ? uint32_t(uint64_t(std::min(length, rest)) * 1000 / bytes_per_second) : 0;
    if (length >= rest) return 0;
    at += 8 + length + length % 2;      // chunks start at even positions
    if (at > size) return 0;
  }
  return 0;
}

class Cue {
 public:
  // Called when the speaker starts to play the tone.
  void begin(uint32_t now, uint32_t duration) {
    started_ = now;
    duration_ = duration;
  }
  bool sounding(uint32_t now) const { return now - started_ < duration_; }
  // Halfway through the tone. "playing" decides only if the length is unknown: the player reports
  // the end when the file is read, which can be before the last sound.
  bool microphone_due(uint32_t now, bool playing) const {
    return duration_ ? now - started_ >= duration_ - std::min(duration_ / 2, most_overlap_ms) : !playing;
  }
  bool finished(uint32_t now, bool playing) const { return duration_ ? !sounding(now) : !playing; }

 private:
  uint32_t started_{0}, duration_{0};
};

inline Cue cue;

// The alarm clock listens for the wake word between two tones. The detector needs a
// moment, so it starts while the tone fades out and stops before the next one.
class Pause {
 public:
  static constexpr uint32_t length_ms = 4000;       // quiet time between two tones
  void begin(uint32_t now, uint32_t duration) {
    started_ = now;
    duration_ = duration;
  }
  // Time from the beginning of a tone to the next one; at least "shortest".
  static uint32_t period(uint32_t duration, uint32_t shortest) { return std::max(shortest, duration + length_ms); }
  bool listening(uint32_t now) const {
    const uint32_t since = now - started_;
    return duration_ && since + warm_up_ms >= duration_ && since < duration_ + length_ms - 500;
  }

 private:
  static constexpr uint32_t warm_up_ms = 1500;
  uint32_t started_{0}, duration_{0};
};
inline Pause pause;
}  // namespace akudiko_cue
