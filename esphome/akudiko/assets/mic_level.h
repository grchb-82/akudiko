#pragma once

// Local, bounded automatic input gain for the ES8311 analogue microphone.
// Only numerical audio statistics cross from the callback to the main loop.
// No PCM storage, additional recording, network traffic or flash writes.
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <mutex>

namespace akudiko_mic_level {

struct Statistics {
  uint32_t samples{0}, peak{0}, clipped{0};
  int32_t minimum{32767}, maximum{-32768};
  int64_t sum{0};
  uint64_t squares{0};
  uint32_t envelope_blocks{0};
  uint64_t envelope_min{0}, envelope_max{0};

  void add_envelope(uint64_t energy, uint32_t count) {
    if (count < 32) return;
    const uint64_t mean_square = energy / count;
    if (!envelope_blocks || mean_square < envelope_min) envelope_min = mean_square;
    envelope_max = std::max(envelope_max, mean_square);
    ++envelope_blocks;
  }

  void add(const uint8_t *data, size_t bytes) {
    if (!data) return;
    uint64_t block_energy = 0;
    uint32_t block_samples = 0;
    for (size_t i = 0; i + 1 < bytes; i += 2) {
      const uint32_t raw = uint32_t(data[i]) | (uint32_t(data[i + 1]) << 8);
      const int32_t sample = raw >= 32768 ? int32_t(raw) - 65536 : int32_t(raw);
      const uint32_t absolute = sample < 0 ? uint32_t(-sample) : uint32_t(sample);
      peak = std::max(peak, absolute);
      minimum = std::min(minimum, sample);
      maximum = std::max(maximum, sample);
      clipped += absolute >= 32112;  // within 2% of full scale
      sum += sample;
      const uint64_t energy = uint64_t(int64_t(sample) * sample);
      squares += energy;
      block_energy += energy;
      ++samples;
      if (++block_samples == 160) {
        add_envelope(block_energy, block_samples);
        block_energy = 0;
        block_samples = 0;
      }
    }
    add_envelope(block_energy, block_samples);
  }
  void merge(const Statistics &other) {
    samples += other.samples;
    peak = std::max(peak, other.peak);
    if (other.samples) {
      minimum = std::min(minimum, other.minimum);
      maximum = std::max(maximum, other.maximum);
    }
    clipped += other.clipped;
    sum += other.sum;
    squares += other.squares;
    if (other.envelope_blocks) {
      if (!envelope_blocks || other.envelope_min < envelope_min) envelope_min = other.envelope_min;
      envelope_max = std::max(envelope_max, other.envelope_max);
      envelope_blocks += other.envelope_blocks;
    }
  }
  float peak_percent() const { return 100.0f * peak / 32768.0f; }
  float clip_percent() const { return samples ? 100.0f * clipped / samples : 0.0f; }
  float dc() const { return samples ? float(double(sum) / samples) : 0.0f; }
  float rms() const {
    if (!samples) return 0;
    const double mean = double(sum) / samples;
    return float(std::sqrt(std::max(0.0, double(squares) / samples - mean * mean)));
  }
};

class Meter {
 public:
  void append(const uint8_t *data, size_t bytes) {
    Statistics block;
    // Bound a callback to one second; normal driver callbacks are much shorter.
    block.add(data, std::min(bytes, size_t(32000)));
    std::lock_guard<std::mutex> lock(mutex_);
    // Avoid unbounded accumulation if the main loop is delayed.
    if (pending_.samples + block.samples > 32000) pending_ = {};
    pending_.merge(block);
  }
  Statistics take() {
    std::lock_guard<std::mutex> lock(mutex_);
    const auto result = pending_;
    pending_ = {};
    return result;
  }
 private:
  std::mutex mutex_;
  Statistics pending_;
};

// Nominal gain in dB, sum of analogue PGA and ADC scale (not acoustic SPL).
// On the tested device, 54 dB yielded only 20% peak. Start at 48 dB and
// allow additional 6 dB steps, below the codec's nominal maximum 72 dB.
// Keep the analogue stage at or below 24 dB to preserve overload headroom.
constexpr int initial_db = 48;
constexpr int maximum_db = 66;
// Automatic control never drops below this level: speech must stay well above
// the converter's resolution, otherwise the wake word is no longer recognised.
constexpr int automatic_minimum_db = 36;
// Above 36 dB only the digital stage rises. More than 54 dB adds no speech
// detail, but clips nearby speech, which makes the wake word unrecognisable.
constexpr int automatic_maximum_db = 54;
// Reduce after this many overloaded 500 ms windows within recovery_ms. One bang
// is ignored; a loudly repeated wake word is one short overload per attempt.
constexpr int overload_windows = 2;
constexpr float overload_clip_percent = 0.1f;
// In a call people speak close to the device. The lower gain keeps loud voices intact;
// call_level.h raises quiet ones afterwards.
constexpr int call_db = 36;
// Return towards initial_db after this time without overload.
constexpr uint32_t recovery_ms = 10000;
struct Gain { uint8_t pga, adc; };  // 3 dB/PGA step, 6 dB/ADC step
inline Gain stages(int db) {
  constexpr Gain values[] = {{0,0},{2,0},{2,1},{4,1},{4,2},
                              {6,2},{8,2},{8,3},{8,4},{8,5},{8,6},{8,7}};
  return values[std::max(0, std::min(maximum_db, db)) / 6];
}
inline int manual_db(float requested) {
  if (!std::isfinite(requested)) return initial_db;
  return int(std::round(std::max(0.0f, std::min(float(maximum_db), requested)) / 6.0f)) * 6;
}

// ES8311 datasheet, registers 0x14 (PGA[3:0]) and 0x16 (ADC_SCALE[2:0]).
// Read/modify/write only these ADC fields; preserve input selection, PDM and
// all other bits, never touch the output volume, routing or clocks.
template<class Codec>
bool apply(Codec &codec, int db) {
  const auto gain = stages(db);
  uint8_t pga, adc;
  if (!codec.read_byte(0x14, &pga) || !codec.read_byte(0x16, &adc)) return false;
  // Refuse to alter a digital or disconnected microphone configuration.
  if ((pga & 0x50) != 0x10) return false;
  const uint8_t wanted_pga = (pga & 0xF0) | gain.pga;
  const uint8_t wanted_adc = (adc & 0xF8) | gain.adc;
  // Reduce stages before increasing other stages, avoiding transient excess gain.
  if (wanted_adc < adc && !codec.write_byte(0x16, wanted_adc)) return false;
  if (wanted_pga != pga && !codec.write_byte(0x14, wanted_pga)) return false;
  if (wanted_adc > adc && !codec.write_byte(0x16, wanted_adc)) return false;
  uint8_t actual_pga, actual_adc;
  return codec.read_byte(0x14, &actual_pga) && codec.read_byte(0x16, &actual_adc) &&
         actual_pga == wanted_pga && actual_adc == wanted_adc;
}

enum class Result { unchanged, applied, failed };
class AutoGain {
 public:
  Meter meter;
  int gain_db() const { return applied_db_; }  // -1 until hardware confirmation
  Statistics last_window() const { return last_; }

  // Main-loop only. safe=false while any speaker/audio announcement is active. A call
  // has a fixed gain, which must also be set while its ring tone or speech is played.
  // Never start, stop, replace or mute the microphone to tune the gain.
  template<class Codec>
  Result tick(Codec &codec, uint32_t now, bool automatic, float manual,
              bool capturing, bool safe, bool call = false) {
    const auto window = meter.take();
    call = call && automatic;
    if (!automatic || automatic != previous_auto_ || call != previous_call_) {
      desired_db_ = call ? call_db : automatic ? initial_db : manual_db(manual);
      low_windows_ = 0;
      loud_windows_ = 0;
    }
    previous_auto_ = automatic;
    previous_call_ = call;
    if (!safe && !call) { low_windows_ = 0; loud_windows_ = 0; return Result::unchanged; }
    if (capturing && window.samples >= 3200) last_ = window;
    else if (!capturing) { low_windows_ = 0; loud_windows_ = 0; last_ = {}; }

    if (applied_db_ >= 0 && automatic && !call && desired_db_ == applied_db_ &&
        capturing && window.samples >= 3200 && now - last_write_ >= 500) {
      // Reduce only on repeated overload. Increase above initial_db only after
      // sustained, varying, low-level but meaningful audio; silence/DC and flat
      // tones cannot boost.
      if (now - last_overload_ >= recovery_ms) loud_windows_ = 0;
      if (window.clip_percent() >= overload_clip_percent) {
        low_windows_ = 0;
        last_overload_ = now;
        loud_windows_ = std::min(loud_windows_ + 1, overload_windows);
        if (loud_windows_ >= overload_windows) {
          // A higher starting gain is reduced first; never raise gain here.
          desired_db_ = std::min(applied_db_, std::max(automatic_minimum_db, applied_db_ - 6));
          loud_windows_ = 0;
        }
      } else if (applied_db_ < initial_db) {
        // Independent of the signal level: after a reduction, normal speech can
        // be too quiet to be measured. Wait for a calm window so that the step
        // does not fall into a spoken wake word.
        low_windows_ = 0;
        if (window.peak < 11469 && now - last_overload_ >= recovery_ms &&
            now - last_write_ >= recovery_ms) {
          desired_db_ = std::min(initial_db, applied_db_ + 6);
        }
      } else {
        const float rms = window.rms();
        // A 6 dB increase doubles amplitude; only raise below 35% peak.
        const bool quiet_signal = window.peak >= 1000 && window.peak < 11469 &&
                                  rms >= 200 && window.peak > 2.5f * rms &&
                                  std::abs(window.dc()) < rms &&
                                  window.envelope_blocks >= 5 &&
                                  window.envelope_max >= 9 * std::max(uint64_t(1), window.envelope_min);
        // Brief pauses between words must not erase the evidence of quiet speech.
        // Expire old evidence after 3 seconds and reset on an adequate peak.
        if (window.peak >= 11469 || now - last_quiet_ >= 3000) low_windows_ = 0;
        if (quiet_signal) {
          low_windows_ = std::min(low_windows_ + 1, 3);
          last_quiet_ = now;
        }
        if (quiet_signal && low_windows_ >= 3 && now - last_write_ >= 1500) {
          desired_db_ = std::min(automatic_maximum_db, applied_db_ + 6);
          low_windows_ = 0;
        }
      }
    }
    if (desired_db_ == applied_db_) return Result::unchanged;
    // Back off after an I2C fault; never block Assist or repeatedly hammer the bus.
    if (failed_ && now - last_attempt_ < 5000) return Result::unchanged;
    last_attempt_ = now;
    if (!apply(codec, desired_db_)) {
      applied_db_ = -1;  // hardware state is unknown, do not report a false value
      failed_ = true;
      meter.take();
      return Result::failed;
    }
    failed_ = false;
    applied_db_ = desired_db_;
    last_write_ = now;
    low_windows_ = 0;
    meter.take();
    return Result::applied;
  }
 private:
  int desired_db_{initial_db}, applied_db_{-1}, low_windows_{0}, loud_windows_{0};
  bool previous_auto_{true}, previous_call_{false}, failed_{false};
  uint32_t last_write_{0}, last_attempt_{0}, last_quiet_{0}, last_overload_{0};
  Statistics last_;
};

inline AutoGain controller;
}  // namespace akudiko_mic_level
