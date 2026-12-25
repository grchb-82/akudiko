#pragma once

// Maps the volume sliders of the signal tones to the ES8311 output volume.
// The codec changes by 127 dB over its range and amplifies above 75 %, so a
// direct percentage is either inaudible or far too loud.
#include <algorithm>
#include <cmath>

namespace akudiko_tone {
constexpr float maximum_db = 5.5f;          // at 100 %; loudest level without clipping
constexpr float db_per_decade = 33.2f;      // half the percentage sounds half as loud

// Codec register 0x32: 0.5 dB per step, 191 = 0 dB, 255 = full scale.
inline float volume_from_db(float db) { return std::max(0.0f, std::min(1.0f, (191.0f + 2.0f * db) / 255.0f)); }
inline float db_from_volume(float volume) { return (255.0f * volume - 191.0f) / 2.0f; }

inline float volume(float percent) {
  if (!(percent > 0.0f)) return 0.0f;
  return volume_from_db(maximum_db + db_per_decade * std::log10(std::min(percent, 100.0f) / 100.0f));
}

// Signal tones are much quieter in night mode; "share" is the remaining part in percent.
inline float volume(float percent, bool night, float share) {
  return volume(night ? percent * share / 100.0f : percent);
}

// Converts a slider value of the former direct scale to the same loudness.
inline float from_direct_percent(float percent) {
  if (!(percent > 0.0f)) return 0.0f;
  const float db = db_from_volume(percent / 100.0f);
  const float converted = 100.0f * std::pow(10.0f, (db - maximum_db) / db_per_decade);
  return std::max(5.0f, std::min(100.0f, 5.0f * std::round(converted / 5.0f)));
}
}  // namespace akudiko_tone
