#pragma once

// Local diagnostic recording. No network, file system or persistent state.
// The microphone callback may run on another FreeRTOS task; only the
// bounded PCM buffer is shared. The controller runs on the main loop.
#include <algorithm>
#include <atomic>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include "mic_level.h"
#ifdef ESP_PLATFORM
#include <esp_heap_caps.h>
#endif

namespace akudiko_mic_test {

constexpr size_t sample_rate = 16000;
constexpr size_t seconds = 5;
constexpr size_t capacity = sample_rate * 2 * seconds;

// A fixed gain for the entire loopback preserves the relative dynamics of
// the recording. Only the playback chunks are transformed; the original
// recording and the diagnostic peak/clipping/RMS readings remain untouched.
struct PlaybackLevel {
  float dc{0.0f}, gain{1.0f};
  static constexpr float target_peak = 26214.0f;  // 80% of 16-bit full scale
  static constexpr float maximum_gain = 8.0f;    // about +18 dB

  static PlaybackLevel from(const akudiko_mic_level::Statistics &stats) {
    PlaybackLevel level;
    if (!stats.samples) return level;
    level.dc = stats.dc();
    const float centered_peak = std::max(std::abs(float(stats.minimum) - level.dc),
                                         std::abs(float(stats.maximum) - level.dc));
    if (centered_peak > 0.0f) {
      level.gain = std::min(maximum_gain, target_peak / centered_peak);
      // Do not turn near-digital-silence into a loud noise floor.
      if (centered_peak < 256.0f || stats.rms() < 32.0f) {
        level.gain = std::min(1.0f, level.gain);
      }
    }
    return level;
  }
  float gain_db() const { return 20.0f * std::log10(gain); }
  void render(const uint8_t *input, uint8_t *output, size_t count) const {
    for (size_t i = 0; i + 1 < count; i += 2) {
      const uint32_t raw = uint32_t(input[i]) | (uint32_t(input[i + 1]) << 8);
      const int32_t sample = raw >= 32768 ? int32_t(raw) - 65536 : int32_t(raw);
      const float scaled = (float(sample) - dc) * gain;
      // Rounding and a bounded final guard prevent overflow; normalised data
      // stays within the target peak without clipping.
      const int32_t pcm = int32_t(std::round(std::max(-target_peak, std::min(target_peak, scaled))));
      const uint16_t bits = static_cast<uint16_t>(pcm);
      output[i] = uint8_t(bits & 0xFF);
      output[i + 1] = uint8_t(bits >> 8);
    }
  }
};

class Recorder {
 public:
  bool prepare() {
    clear();
    std::lock_guard<std::mutex> lock(mutex_);
#ifdef ESP_PLATFORM
    data_ = static_cast<uint8_t *>(heap_caps_malloc(capacity, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
#else
    data_ = static_cast<uint8_t *>(std::malloc(capacity));
#endif
    accepting_.store(data_ != nullptr);
    return data_ != nullptr;
  }

  void append(const uint8_t *input, size_t count) {
    if (!accepting_.load() || input == nullptr) return;
    std::lock_guard<std::mutex> lock(mutex_);
    if (!accepting_.load()) return;
    const size_t n = std::min(count, capacity - size_) & ~size_t(1);
    if (n != 0) {
      std::memcpy(data_ + size_, input, n);
      size_ += n;
    }
    if (size_ == capacity) accepting_.store(false);
  }

  void freeze() {
    std::lock_guard<std::mutex> lock(mutex_);
    accepting_.store(false);
  }

  size_t size() {
    std::lock_guard<std::mutex> lock(mutex_);
    return size_;
  }

  // Only the main loop accesses data(), and only after freeze().
  const uint8_t *data() const { return data_; }

  void clear() {
    std::lock_guard<std::mutex> lock(mutex_);
    accepting_.store(false);
    if (data_ != nullptr) {
      // Volatile writes prevent the compiler from eliminating the wipe.
      volatile uint8_t *p = data_;
      for (size_t i = 0; i < size_; ++i) p[i] = 0;
      std::free(data_);
      data_ = nullptr;
    }
    size_ = 0;
  }

 private:
  std::mutex mutex_;
  std::atomic<bool> accepting_{false};
  uint8_t *data_{nullptr};
  size_t size_{0};
};

enum class Phase {
  idle, preparing, starting, recording, stopping_capture, playing, draining,
  cleaning, done, cancelled, busy, muted, error
};

class Controller {
 public:
  Recorder recorder;

  Phase phase() const { return phase_; }
  bool active() const {
    return phase_ >= Phase::preparing && phase_ <= Phase::cleaning;
  }

  // A tap reserves the audio path before the next wake-word polling tick.
  void tap(uint32_t now) {
    if (active()) {
      cancel();
    } else {
      cancel_ = false;
      captured_ = 0;
      offset_ = 0;
      detail_ = nullptr;
      statistics_ = {};
      playback_level_ = {};
      set(Phase::preparing, now);
    }
  }

  void cancel() {
    if (active()) {
      cancel_ = true;
      // Disable the callback immediately, not at the next interval.
      recorder.freeze();
    }
  }

  size_t captured_bytes() { return active() && phase_ == Phase::recording ? recorder.size() : captured_; }
  size_t played_bytes() const { return offset_; }
  const akudiko_mic_level::Statistics &statistics() const { return statistics_; }
  float playback_gain_db() const { return playback_level_.gain_db(); }

  const char *status() const {
    if ((phase_ == Phase::busy || phase_ == Phase::error) && detail_ != nullptr) return detail_;
    switch (phase_) {
      case Phase::idle: return "5 Sekunden";
      case Phase::preparing:
      case Phase::starting: return "Starte...";
      case Phase::recording: return "Aufnahme...";
      case Phase::stopping_capture: return "Bitte warten";
      case Phase::playing:
      case Phase::draining: return "Wiedergabe...";
      case Phase::cleaning: return "Beende...";
      case Phase::done: return "Test beendet";
      case Phase::cancelled: return "Abgebrochen";
      case Phase::busy: return "Audio belegt";
      case Phase::muted: return "Stummgeschaltet";
      default: return "Audiofehler";
    }
  }

  // Hardware-independent sequencing; only the adapter knows ESPHome audio
  // objects. All waits are bounded and non-blocking.
  template<class Hardware>
  void tick(uint32_t now, Hardware &hw) {
    if (!active()) return;

    if (phase_ == Phase::cleaning) {
      if ((!owns_mic_ || hw.mic_stopped() || hw.assist_busy()) &&
          (!owns_speaker_ || hw.speaker_stopped())) {
        finish_cleanup(now);
      } else if (elapsed(now) >= 3000) {
        detail_ = "Audiofreigabe Timeout";
        result_ = Phase::error;
        finish_cleanup(now);
      }
      return;
    }

    // Existing Assist and HA announcements own their respective audio paths.
    if (hw.assist_busy() || hw.announcement() || hw.other_diagnostic()) {
      abort(now, hw, Phase::busy, hw.announcement() ? "HA-Audio aktiv" :
                                hw.assist_busy() ? "Assist aktiv" : "Audiotest aktiv");
      return;
    }
    if (cancel_) {
      abort(now, hw, Phase::cancelled);
      return;
    }
    if (hw.muted()) {
      abort(now, hw, Phase::muted);
      return;
    }

    switch (phase_) {
      case Phase::preparing:
        // The physical bus can remain busy briefly after a source has drained.
        // Do not start a capture until both mixer inputs and the I2S output are idle.
        if (hw.detector_running()) hw.stop_detector();
        if (!hw.detector_running() && hw.mic_stopped() && hw.audio_path_idle()) {
          if (!recorder.prepare()) {
            abort(now, hw, Phase::error, "Speicherfehler");
            break;
          }
          owns_mic_ = true;
          mic_stop_requested_ = false;
          hw.start_mic();
          set(Phase::starting, now);
        } else if (elapsed(now) >= 3000) {
          abort(now, hw, Phase::busy, hw.audio_path_idle() ? "Mikrofon belegt" : "Lautsprecher belegt");
        }
        break;

      case Phase::starting:
        if (hw.mic_running()) {
          if (!hw.format_ok()) {
            abort(now, hw, Phase::error, "Audioformat falsch");
            break;
          }
          set(Phase::recording, now);
        } else if (elapsed(now) >= 2000) {
          abort(now, hw, Phase::error, "Mikrofon startet nicht");
        }
        break;

      case Phase::recording:
        if (recorder.size() == capacity) {
          recorder.freeze();
          captured_ = recorder.size();
          statistics_.add(recorder.data(), captured_);
          playback_level_ = PlaybackLevel::from(statistics_);
          release_mic(hw);
          set(Phase::stopping_capture, now);
        } else if (!hw.mic_running() || elapsed(now) >= 6500) {
          abort(now, hw, Phase::error, "Aufnahme unvollst.");
        }
        break;

      case Phase::stopping_capture:
        if (hw.mic_stopped() && hw.audio_path_idle()) {
          owns_mic_ = false;
          hw.configure_speaker();
          owns_speaker_ = true;
          offset_ = 0;
          set(Phase::playing, now);
        } else if (elapsed(now) >= 3000) {
          abort(now, hw, Phase::busy, hw.mic_stopped() ? "Lautsprecher belegt" : "Mikrofon belegt");
        }
        break;

      case Phase::playing: {
        if (elapsed(now) >= 10000) {
          abort(now, hw, Phase::error, "Wiedergabe blockiert");
          break;
        }
        // Non-blocking, respect partial writes and speaker backpressure.
        const size_t chunk = std::min(playback_chunk_.size(), capacity - offset_);
        playback_level_.render(recorder.data() + offset_, playback_chunk_.data(), chunk);
        const size_t accepted = hw.play(playback_chunk_.data(), chunk);
        // The mixer copies accepted data into its ring buffer synchronously.
        volatile uint8_t *scratch = playback_chunk_.data();
        for (size_t i = 0; i < chunk; ++i) scratch[i] = 0;
        // A partial write is retried at the original PCM offset; rendering is
        // deterministic and holds no history that a short write could corrupt.
        if (accepted > chunk || (accepted & 1)) {
          abort(now, hw, Phase::error, "PCM-Schreibfehler");
          break;
        }
        offset_ += accepted;
        if (offset_ == capacity) {
          hw.finish_speaker();
          set(Phase::draining, now);
        }
        break;
      }

      case Phase::draining:
        if (hw.speaker_stopped()) {
          owns_speaker_ = false;
          recorder.clear();
          set(Phase::done, now);
        } else if (elapsed(now) >= 3000) {
          abort(now, hw, Phase::error, "Wiedergabe endet nicht");
        }
        break;

      default: break;
    }
  }

 private:
  template<class Hardware>
  void abort(uint32_t now, Hardware &hw, Phase reason, const char *detail = nullptr) {
    recorder.freeze();
    captured_ = recorder.size();
    release_mic(hw);
    // This stops only the dedicated test input, not HA's announcement input.
    if (owns_speaker_) hw.stop_speaker();
    detail_ = detail;
    // Don't retain the recording while waiting for the drivers to stop.
    recorder.clear();
    result_ = reason;
    set(Phase::cleaning, now);
  }

  template<class Hardware>
  void release_mic(Hardware &hw) {
    // Pair each start with exactly one stop: newer I2S drivers count listeners.
    if (owns_mic_ && !mic_stop_requested_) {
      mic_stop_requested_ = true;
      hw.stop_mic();
    }
  }

  void finish_cleanup(uint32_t now) {
    owns_mic_ = false;
    owns_speaker_ = false;
    cancel_ = false;
    set(result_, now);
  }

  uint32_t elapsed(uint32_t now) const { return now - started_; }
  void set(Phase value, uint32_t now) {
    phase_ = value;
    started_ = now;
  }

  Phase phase_{Phase::idle};
  Phase result_{Phase::idle};
  uint32_t started_{0};
  size_t offset_{0};
  size_t captured_{0};
  akudiko_mic_level::Statistics statistics_;
  PlaybackLevel playback_level_;
  // Fixed, wiped scratch in static controller storage; no large loop-task stack allocation.
  std::array<uint8_t, 1280> playback_chunk_{};
  const char *detail_{nullptr};
  bool cancel_{false};
  bool owns_mic_{false};
  bool mic_stop_requested_{false};
  bool owns_speaker_{false};
};

// Thin ESPHome adapter; copies the actual microphone format to the speaker.
template<class Mic, class TestSpeaker, class OutputSpeaker, class HASpeaker, class Detector>
class AudioHardware {
 public:
  AudioHardware(Mic *mic, TestSpeaker *speaker, OutputSpeaker *output, HASpeaker *ha_speaker,
                Detector *detector, bool assist, bool announcing, bool diagnostic, bool output_muted)
      : mic_(*mic), speaker_(*speaker), output_(*output), ha_speaker_(*ha_speaker),
        detector_(*detector), assist_(assist), announcing_(announcing),
        diagnostic_(diagnostic), output_muted_(output_muted) {}

  bool assist_busy() const { return assist_; }
  bool announcement() const { return announcing_; }
  bool other_diagnostic() const { return diagnostic_; }
  bool muted() { return output_muted_ || mic_.get_mute_state(); }
  bool detector_running() { return detector_.is_running(); }
  void stop_detector() { detector_.stop(); }
  bool mic_running() { return mic_.is_running(); }
  bool mic_stopped() { return mic_.is_stopped(); }
  void start_mic() { mic_.start(); }
  void stop_mic() { mic_.stop(); }
  bool speaker_stopped() { return speaker_.is_stopped(); }
  bool audio_path_idle() {
    return speaker_.is_stopped() && output_.is_stopped() && ha_speaker_.is_stopped();
  }
  void stop_speaker() { speaker_.stop(); }
  void finish_speaker() { speaker_.finish(); }

  bool format_ok() {
    const auto format = mic_.get_audio_stream_info();
    return format.get_bits_per_sample() == 16 &&
           format.get_channels() == 1 && format.get_sample_rate() == sample_rate;
  }

  void configure_speaker() { speaker_.set_audio_stream_info(mic_.get_audio_stream_info()); }
  size_t play(const uint8_t *data, size_t count) { return speaker_.play(data, count); }

 private:
  Mic &mic_;
  TestSpeaker &speaker_;
  OutputSpeaker &output_;
  HASpeaker &ha_speaker_;
  Detector &detector_;
  bool assist_, announcing_, diagnostic_, output_muted_;
};

inline Controller controller;

}  // namespace akudiko_mic_test
