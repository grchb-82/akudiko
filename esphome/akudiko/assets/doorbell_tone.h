#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <string>
#include "transfer.h"

// The sound that all other devices play when somebody rings: the ring tone of a call, a recording
// that was made while the doorbell was learnt, or a file. The integration has the last two.
namespace akudiko_doorbell {
constexpr size_t tone_rate = 16000;                  // samples per second, 16 bit, one channel
constexpr size_t tone_header = 44;                   // of a WAV file
constexpr size_t tone_longest = 5 * tone_rate;       // samples of a recording
constexpr size_t tone_rest = tone_rate * 2 / 5;      // silence at the end, so that two sounds stay apart

inline void write_tone_header(uint8_t *out, size_t samples) {
  const auto number = [out](size_t place, uint32_t value, int bytes) {
    for (int i = 0; i < bytes; ++i) out[place + i] = uint8_t(value >> (8 * i));
  };
  std::memcpy(out, "RIFF....WAVEfmt ", 16);
  number(4, tone_header - 8 + samples * 2, 4);
  number(16, 16, 4);
  number(20, 1, 2);
  number(22, 1, 2);
  number(24, tone_rate, 4);
  number(28, tone_rate * 2, 4);
  number(32, 2, 2);
  number(34, 16, 2);
  std::memcpy(out + 36, "data", 4);
  number(40, samples * 2, 4);
}

// ---- Recording -------------------------------------------------------------------------
// Keeps the last seconds while the doorbell is learnt, and of these only the ringing that is most
// like the others. append() runs on the task of the microphone, everything else in the main loop.
class Recording {
 public:
  void start() {
    release();
    std::lock_guard<std::mutex> lock(mutex_);
    open_ = memory_.reserve(ring * 2) && best_.reserve(tone_header + (tone_longest + before + tone_rest) * 2);
  }
  void append(const uint8_t *data, size_t bytes) {
    if (!open_.load()) return;
    std::lock_guard<std::mutex> lock(mutex_);
    if (!open_.load()) return;
    auto *memory = reinterpret_cast<int16_t *>(memory_.data());
    size_t place = written_.load();
    for (size_t i = 0; i + 1 < bytes; i += 2) std::memcpy(&memory[place++ % ring], data + i, 2);
    written_ = place;
  }
  // Follows the sound step by step. "same": it was found to be the doorbell, "difference" to the other times.
  void follow(bool quiet, bool same, float difference) {
    if (!open_.load()) return;
    const size_t written = written_.load();
    if (!sounding_) {
      if (quiet) return;
      sounding_ = true;
      pause_ = 0;
      found_ = finished_ = false;
      begin_ = written > before ? written - before : 0;
    }
    pause_ = quiet ? pause_ + 1 : 0;
    if (same) {
      found_ = true;
      difference_ = difference;
    }
    const bool ended = pause_ >= 8;
    if (!finished_ && (ended || written - begin_ >= tone_longest + before)) {
      finished_ = true;
      if (found_ && difference_ <= smallest_) keep(std::min(written - begin_, tone_longest + before));
    }
    if (ended) sounding_ = false;
  }
  // The microphone is no longer needed, the recording is.
  void stop() {
    std::lock_guard<std::mutex> lock(mutex_);
    open_ = false;
    memory_.release();
  }
  void release() {
    stop();
    best_.release();
    written_ = 0;
    size_ = 0;
    smallest_ = 2.0f;
    sounding_ = false;
  }
  bool ready() const { return size_ > 0; }
  const uint8_t *data() { return best_.data(); }       // a WAV file
  size_t size() const { return size_; }

 private:
  static constexpr size_t ring = 7 * tone_rate, block = tone_rate / 100;
  static constexpr size_t before = tone_rate * 3 / 10;  // the sound has begun a bit before it was noticed

  // Without the silence around it, as loud as possible and with soft ends.
  void keep(size_t length) {
    const auto *memory = reinterpret_cast<const int16_t *>(memory_.data());
    auto *out = reinterpret_cast<int16_t *>(best_.data() + tone_header);
    float mean = 0;
    for (size_t i = 0; i < length; ++i) mean += memory[(begin_ + i) % ring];
    mean /= float(std::max<size_t>(1, length));
    const auto level = [&](size_t start) {
      float peak = 0;
      for (size_t i = start; i < std::min(start + block, length); ++i)
        peak = std::max(peak, std::fabs(memory[(begin_ + i) % ring] - mean));
      return peak;
    };
    float peak = 0;
    for (size_t i = 0; i < length; i += block) peak = std::max(peak, level(i));
    if (peak < 100.0f) return;
    size_t first = 0, last = 0;
    bool heard = false;
    for (size_t i = 0; i < length; i += block) {
      if (level(i) < peak * 0.04f) continue;
      if (!heard) first = i;
      heard = true;
      last = std::min({i + 5 * block, length, first + tone_longest});
    }
    const size_t samples = last - first, fade_in = std::min(samples, block / 2), fade_out = std::min(samples, 10 * block);
    const float gain = std::min(24.0f, 26214.0f / peak);
    for (size_t i = 0; i < samples; ++i) {
      const float fade = std::min({1.0f, float(i) / fade_in, float(samples - 1 - i) / fade_out});
      out[i] = int16_t(std::lround((memory[(begin_ + first + i) % ring] - mean) * gain * fade));
    }
    std::fill(out + samples, out + samples + tone_rest, 0);
    write_tone_header(best_.data(), samples + tone_rest);
    size_ = tone_header + (samples + tone_rest) * 2;
    smallest_ = difference_;
  }

  std::mutex mutex_;
  std::atomic<bool> open_{false};
  akudiko_transfer::Buffer memory_, best_;
  std::atomic<size_t> written_{0};
  size_t begin_{0}, size_{0};
  int pause_{0};
  bool sounding_{false}, found_{false}, finished_{false};
  float difference_{0}, smallest_{2.0f};
};
inline Recording captured;

// "seconds,camera,whole,size,pause,share,night" from the integration. The last value is 1 if this was
// chosen for the night; before that, a device in night mode does nothing.
inline bool for_the_night(const std::string &info) {
  int night = 0;
  return std::sscanf(info.c_str(), "%*d,%*d,%*d,%*d,%*d,%*d,%d", &night) == 1 && night == 1;
}

// ---- Playing ---------------------------------------------------------------------------
class Chime {
 public:
  static constexpr uint32_t moment = 600;   // ms in which this device may still hear the doorbell itself
  static constexpr uint32_t latest = 4000;  // afterwards the sound would only confuse

  // Without "pause" there is no sound.
  // Size 0 is the ring tone of a call. During the pause nobody listens for the doorbell, because
  // the sound of one device would be the doorbell for another one. "share" is the part of the
  // usual volume in percent.
  void ring(const std::string &info, bool audible, uint32_t now) {
    int size = -1, pause = 0, share = 100;
    if (std::sscanf(info.c_str(), "%*d,%*d,%*d,%d,%d,%d", &size, &pause, &share) < 2) return;
    pause_begins_ = now + moment;
    pause_ms_ = uint32_t(std::clamp(pause, 0, 60000));
    if (!audible || size < 0 || size_t(size) > tone_header + (tone_longest + tone_rest) * 2 || step_ != Step::idle ||
        (heard_ && now - heard_at_ < 5000)) return;
    wanted_ = size_t(size);
    share_ = std::clamp(share, 0, 100) / 100.0f;
    times_ = 2;
    begun_ = now;
    set(Step::wait, now);
  }
  // This device has heard the doorbell itself.
  void heard(uint32_t now) {
    heard_ = true;
    heard_at_ = now;
    times_ = 0;
    if (step_ == Step::wait) step_ = Step::idle;
  }
  // Plays a recording once on this device.
  bool listen(const uint8_t *data, size_t size, uint32_t now) {
    if (step_ != Step::idle || !store(data, size)) return false;
    times_ = 1;
    share_ = 1.0f;
    wanted_ = 0;
    begun_ = now;
    set(Step::start, now);
    return true;
  }

  bool idle() const { return step_ == Step::idle; }
  // The sound comes before the picture, which may take its time.
  bool loading() const { return step_ == Step::fetch || (step_ == Step::wait && wanted_ > 0); }
  bool deaf(uint32_t now) const { return now - pause_begins_ < pause_ms_; }
  bool due(uint32_t now) const { return step_ == Step::play && now - begun_ < latest; }
  // The file to play, or none for the ring tone of a call.
  const uint8_t *data() { return sound_.data(); }
  size_t size() const { return sound_.size(); }
  int times() const { return times_; }
  float share() const { return share_; }

  // Hardware: allowed(), request(size) starts fetching the sound, answer() returns 0 while busy, 1 with
  // the sound at received(), otherwise -1, release(), play() returns false if the speaker is taken by
  // another tone, and silent().
  template<class Hardware> void tick(uint32_t now, Hardware &hw) {
    switch (step_) {
      case Step::wait:
        if (wanted_ > 0 && now - begun_ < latest / 2) {
          if (hw.request(wanted_)) set(Step::fetch, now);
        } else if (now - begun_ >= moment) {
          set(Step::start, now);
        }
        break;
      case Step::fetch: {
        const int answer = hw.answer();
        if (answer == 0) break;
        // If it does not arrive, the ring tone is better than nothing.
        if (answer > 0) store(hw.received(), wanted_);
        hw.release();
        wanted_ = 0;
        if (times_ > 0) set(Step::wait, now);
        else finish();
        break;
      }
      case Step::start:
        if (!hw.allowed() || now - begun_ >= latest) finish();
        else if (hw.play()) set(Step::play, now);
        break;
      case Step::play:
        // The player reads the memory, so it is kept until nothing has been heard for a while.
        if (!hw.silent()) quiet_since_ = now;
        else if (now - quiet_since_ >= 1000) finish();
        break;
      default: break;
    }
  }

 private:
  enum class Step { idle, wait, fetch, start, play };

  void set(Step step, uint32_t now) {
    step_ = step;
    quiet_since_ = now;
  }
  void finish() {
    sound_.release();
    step_ = Step::idle;
  }
  bool store(const uint8_t *data, size_t size) {
    if (data == nullptr || size <= tone_header || std::memcmp(data, "RIFF", 4) != 0 || !sound_.reserve(size)) return false;
    std::memcpy(sound_.data(), data, size);
    return true;
  }

  Step step_{Step::idle};
  akudiko_transfer::Buffer sound_;
  size_t wanted_{0};
  int times_{0};
  float share_{1.0f};
  uint32_t begun_{0}, quiet_since_{0}, heard_at_{0}, pause_begins_{0}, pause_ms_{0};
  bool heard_{false};
};
inline Chime chime;
}  // namespace akudiko_doorbell
