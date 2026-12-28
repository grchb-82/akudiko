#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstring>
#include "esphome/components/speaker/speaker.h"
#include "esphome/core/hal.h"
#include "esphome/core/helpers.h"

// Sound of the radio on its way from the player to the speaker: its own volume, silence while somebody
// speaks or a tone sounds, and the levels of what is heard right now for the page "Radio".
namespace akudiko_radio {
constexpr int sample_rate = 16000, samples_per_ms = sample_rate / 1000, bytes_per_ms = 2 * samples_per_ms;

// Short memory of the sound; the audio task writes, the main loop reads what is a little older.
class Memory {
 public:
  static constexpr uint32_t length = 16384;          // samples, about one second; more than all buffers behind it
  void open() {
    if (samples_ == nullptr) samples_ = esphome::RAMAllocator<int16_t>().allocate(length);
  }
  bool ready() const { return samples_ != nullptr; }
  void append(const int16_t *data, uint32_t count) {
    if (!ready()) return;
    const uint32_t at = written_.load(std::memory_order_relaxed);
    for (uint32_t done = 0; done < count;) {
      const uint32_t begin = (at + done) % length, part = std::min(count - done, length - begin);
      std::memcpy(samples_ + begin, data + done, part * sizeof(int16_t));
      done += part;
    }
    written_.store(at + count, std::memory_order_release);
  }
  uint32_t written() const { return written_.load(std::memory_order_acquire); }
  // Samples that end at "end"; false if they are not there any more or not yet.
  bool read(uint32_t end, float *out, uint32_t count) const {
    const uint32_t behind = written() - end;
    if (!ready() || behind > length || behind + count > length - 2048) return false;
    for (uint32_t i = 0; i < count; ++i) out[i] = samples_[(end - count + i) % length];
    return true;
  }

 private:
  int16_t *samples_{nullptr};
  std::atomic<uint32_t> written_{0};
};

// Fifteen bands from deep to high notes, each from 0 to 1.
class Spectrum {
 public:
  static constexpr int bands = 15, size = 512;
  std::array<float, bands> level{};

  // "ms" is the time since the last call; the levels rise at once and fall slowly.
  void update(const Memory &memory, uint32_t end, uint32_t ms) {
    if (window_[size / 2] == 0)
      for (int i = 0; i < size; ++i) window_[i] = 0.5f - 0.5f * std::cos(2 * float(M_PI) * i / (size - 1));
    if (!memory.read(end, real_.data(), size)) return sink(ms);
    for (int i = 0; i < size; ++i) real_[i] *= window_[i];
    imaginary_.fill(0);
    transform();
    std::array<float, bands> loud;
    float top = 0;
    for (int band = 0; band < bands; ++band) {
      const int from = edge(band), to = std::max(from + 1, edge(band + 1));
      float power = 0;
      for (int k = from; k < to; ++k) power = std::max(power, real_[k] * real_[k] + imaginary_[k] * imaginary_[k]);
      // Music has less energy in high notes; without this they would hardly be seen.
      loud[band] = 10 * std::log10(power + 1) + 2.2f * band;
      top = std::max(top, loud[band]);
    }
    // Follows the loudness of the station, but silence stays silence.
    peak_ = std::max({top, peak_ - ms * 0.006f, quiet});
    for (int band = 0; band < bands; ++band) {
      const float now = std::max(0.0f, std::min(1.0f, 1 + (loud[band] - peak_) / 32));
      level[band] = std::max(now, level[band] - ms * slope);
    }
  }
  // Nothing is heard.
  void sink(uint32_t ms) {
    for (auto &value : level) value = std::max(0.0f, value - ms * slope);
  }

 private:
  static constexpr float slope = 0.0028f;            // how much a level falls in a millisecond
  static constexpr float quiet = 85;                 // dB of the loudest band below which nothing is amplified
  // First line of a band; the bands reach from 70 to 7000 Hz.
  static int edge(int band) {
    return std::max(2, int(70.0f * std::pow(100.0f, float(band) / bands) * size / sample_rate + 0.5f));
  }
  // Fourier transform in place
  void transform() {
    for (int i = 1, j = 0; i < size; ++i) {
      int bit = size >> 1;
      for (; j & bit; bit >>= 1) j ^= bit;
      j ^= bit;
      if (i < j) std::swap(real_[i], real_[j]);
    }
    for (int step = 2; step <= size; step <<= 1) {
      const float angle = -2 * float(M_PI) / step, turn_r = std::cos(angle), turn_i = std::sin(angle);
      float r = 1, im = 0;
      for (int k = 0; k < step / 2; ++k) {
        for (int i = k; i < size; i += step) {
          const int j = i + step / 2;
          const float a = real_[j] * r - imaginary_[j] * im, b = real_[j] * im + imaginary_[j] * r;
          real_[j] = real_[i] - a;
          imaginary_[j] = imaginary_[i] - b;
          real_[i] += a;
          imaginary_[i] += b;
        }
        const float next = r * turn_r - im * turn_i;
        im = r * turn_i + im * turn_r;
        r = next;
      }
    }
  }
  std::array<float, size> real_{}, imaginary_{}, window_{};
  float peak_{quiet};
};

// Half the percentage sounds half as loud, as with the signal tones; 100 % is as loud as the voice.
inline float gain_of(float volume) {
  return volume < 0.005f ? 0.0f : std::pow(10.0f, 33.2f * std::log10(std::min(1.0f, volume)) / 20.0f);
}

// Speaker of the player "Radio". What it gets is passed on to the mixer.
class Output : public esphome::speaker::Speaker {
 public:
  Memory memory;

  explicit Output(esphome::speaker::Speaker *behind) : behind_(behind) {
    behind_->add_audio_output_callback([this](uint32_t frames, int64_t at) {
      heard_ += frames;
      heard_at_ = uint32_t(at / 1000);
      this->audio_output_callback_(frames, at);
    });
  }

  // Silence for something more important. The radio runs on unheard, so that it is not late afterwards.
  void hush(bool hushed) { hushed_ = hushed; }
  bool hushed() const { return hushed_; }
  // Regularly from the main loop. The player looks at the state of this speaker, which is that of the real one.
  void tick() {
    if (hushed_ && !behind_->is_stopped()) behind_->stop();
    follow();
  }
  bool sounding() const { return !hushed_ && !behind_->is_stopped(); }
  bool quiet() const { return behind_->is_stopped(); }
  // Number of the sample that is heard now
  uint32_t heard(uint32_t now) const {
    const uint32_t since = std::min<uint32_t>(now - heard_at_, 100);
    const uint32_t newest = memory.written(), at = heard_.load() + since * samples_per_ms;
    return int32_t(newest - at) < 0 ? newest : at;
  }

#ifdef USE_ESP32
  size_t play(const uint8_t *data, size_t length, TickType_t ticks) override {
    playing_ = true;
    if (hushed_) return drop(length, ticks);
    if (behind_->is_stopped()) {
      behind_->set_audio_stream_info(this->audio_stream_info_);
      heard_ = memory.written();                     // nothing of the last piece is still to come
      gain_ = 0;                                     // begins softly
    }
    const uint32_t count = std::min<size_t>(length / 2, scaled_.size());
    if (!count) return length;                       // half a sample at the end of a file
    const auto *samples = reinterpret_cast<const int16_t *>(data);
    const float target = muted_ ? 0.0f : wanted_.load();
    float gain = gain_;
    for (uint32_t i = 0; i < count; ++i) {
      gain = next(gain, target);
      scaled_[i] = int16_t(std::lround(samples[i] * gain));
    }
    const uint32_t taken = behind_->play(reinterpret_cast<const uint8_t *>(scaled_.data()), count * 2, ticks) / 2;
    for (uint32_t i = 0; i < taken; ++i) gain_ = next(gain_, target);
    memory.append(samples, taken);
    follow();
    return taken * 2;
  }
#endif
  size_t play(const uint8_t *data, size_t length) override { return this->play(data, length, 0); }
  void start() override {}                           // begins with the first sound
  void stop() override { end(); behind_->stop(); follow(); }
  void finish() override { end(); behind_->finish(); follow(); }
  bool has_buffered_data() const override { return behind_->has_buffered_data(); }
  // The volume of the display and of Home Assistant is only that of the radio, never that of the voice.
  void set_volume(float volume) override { this->volume_ = volume; wanted_ = gain_of(volume); }
  float get_volume() override { return this->volume_; }
  void set_mute_state(bool muted) override { this->mute_state_ = muted; muted_ = muted; }
  bool get_mute_state() override { return this->mute_state_; }

 private:
  static constexpr float slope = 1.0f / (sample_rate * 0.3f);     // from silent to loudest in 0.3 s
  static float next(float gain, float target) {
    return gain < target ? std::min(target, gain + slope) : std::max(target, gain - slope);
  }
  // As fast as it would have been played
  size_t drop(size_t length, TickType_t ticks) {
    const size_t taken = std::min<size_t>(length, pdTICKS_TO_MS(ticks) * bytes_per_ms);
    if (taken) vTaskDelay(pdMS_TO_TICKS(taken / bytes_per_ms));
    follow();
    return taken;
  }
  void end() { playing_ = false; }
  void follow() {
    namespace speaker = esphome::speaker;
    this->state_ = hushed_ && playing_ ? speaker::STATE_RUNNING
                   : behind_->is_stopped() ? speaker::STATE_STOPPED
                   : behind_->is_running() ? speaker::STATE_RUNNING : speaker::STATE_STARTING;
  }

  esphome::speaker::Speaker *behind_;
  std::array<int16_t, 512> scaled_{};                // only used by the audio task
  float gain_{0};
  std::atomic<float> wanted_{0};
  std::atomic<bool> hushed_{false}, playing_{false}, muted_{false};
  std::atomic<uint32_t> heard_{0}, heard_at_{0};
};

inline Spectrum spectrum;
inline Output *sound = nullptr;                      // set while booting, before the player starts
}  // namespace akudiko_radio
