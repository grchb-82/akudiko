#pragma once

// Volume of speech and signal tones in decibels. 0 dB is the loudest level without
// distortion of a full-scale sound; above it the codec amplifies.
#include <algorithm>
#include <cmath>
#include <cstdint>

namespace akudiko_tone {
// Range of the media players from 0 to 100 %: 3 dB for every 5 %, and 0 dB at 80 %.
// firmware.yaml sets the same limits as volume_min and volume_max of every player.
constexpr float quietest_db = -48.0f, loudest_db = 12.0f;
inline float volume_from_db(float db) {
  return std::max(0.0f, std::min(1.0f, (db - quietest_db) / (loudest_db - quietest_db)));
}
inline float db_from_volume(float volume) { return quietest_db + volume * (loudest_db - quietest_db); }

// Sliders of the signal tones.
constexpr float maximum_db = 5.5f;          // at 100 %; loudest level without clipping
constexpr float db_per_decade = 33.2f;      // half the percentage sounds half as loud

inline float db_from_percent(float percent) {
  return maximum_db + db_per_decade * std::log10(std::min(percent, 100.0f) / 100.0f);
}
inline float volume(float percent) {
  constexpr float barely_audible = 0.005f;  // zero would mute the tone
  return percent > 0.0f ? std::max(barely_audible, volume_from_db(db_from_percent(percent))) : 0.0f;
}

// Signal tones are much quieter in night mode; "share" is the remaining part in percent.
inline float volume(float percent, bool night, float share) {
  return volume(night ? percent * share / 100.0f : percent);
}

// What a very quiet tone still lacks below the range of the player, in dB for the mixer.
inline uint8_t softening(float percent, bool night, float share) {
  if (night) percent *= share / 100.0f;
  if (!(percent > 0.0f)) return 0;
  return static_cast<uint8_t>(std::lround(std::max(0.0f, std::min(50.0f, quietest_db - db_from_percent(percent)))));
}

// Converts a slider value of the former direct scale to the same loudness. That scale
// was the codec register: 0.5 dB per step, 191 of 255 is 0 dB.
inline float from_direct_percent(float percent) {
  if (!(percent > 0.0f)) return 0.0f;
  const float db = (255.0f * percent / 100.0f - 191.0f) / 2.0f;
  const float converted = 100.0f * std::pow(10.0f, (db - maximum_db) / db_per_decade);
  return std::max(5.0f, std::min(100.0f, 5.0f * std::round(converted / 5.0f)));
}
}  // namespace akudiko_tone
