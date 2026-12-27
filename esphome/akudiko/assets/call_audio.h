#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <mutex>
#ifdef ESP_PLATFORM
#include <esp_heap_caps.h>
#endif
#include "call_level.h"
#include "call_packet.h"

// Speech buffers of a call and the handover of the shared I2S bus between
// microphone and speaker. Only one of both runs at a time.
namespace akudiko_call {

// Ring of fixed frames; the oldest frame is dropped when it is full. The memory
// is only taken during a call and comes from the PSRAM.
template<size_t Frames> class FrameQueue {
 public:
  void push(const uint8_t *data, size_t size) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!frames_ && !(frames_ = allocate(Frames * frame_size))) return;
    while (size) {
      const size_t part = std::min(size, frame_size - fill_);
      std::memcpy(frame((head_ + count_) % Frames) + fill_, data, part);
      fill_ += part, data += part, size -= part;
      if (fill_ < frame_size) continue;
      fill_ = 0;
      if (count_ + 1 < Frames) ++count_;
      else head_ = (head_ + 1) % Frames;
    }
  }
  bool pop(uint8_t *out) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!count_) return false;
    std::memcpy(out, frame(head_), frame_size);
    head_ = (head_ + 1) % Frames;
    --count_;
    return true;
  }
  size_t size() {
    std::lock_guard<std::mutex> lock(mutex_);
    return count_;
  }
  void clear() {
    std::lock_guard<std::mutex> lock(mutex_);
    if (frames_) std::memset(frames_, 0, Frames * frame_size);  // no speech remains in memory
    std::free(frames_);
    frames_ = nullptr;
    head_ = count_ = fill_ = 0;
  }

 private:
  uint8_t *frame(size_t index) { return frames_ + index * frame_size; }
  static uint8_t *allocate(size_t size) {
#ifdef ESP_PLATFORM
    return static_cast<uint8_t *>(heap_caps_malloc_prefer(size, 2, MALLOC_CAP_SPIRAM, MALLOC_CAP_DEFAULT));
#else
    return static_cast<uint8_t *>(std::malloc(size));
#endif
  }

  std::mutex mutex_;
  uint8_t *frames_{nullptr};
  size_t head_{0}, count_{0}, fill_{0};
};

class Audio {
 public:
  static constexpr size_t prebuffer = 5;  // 100 ms against irregular Wi-Fi

  // Called from the microphone task.
  void captured(const uint8_t *data, size_t size) {
    if (capturing_.load()) outgoing_.push(data, size);
  }
  bool next_frame(uint8_t *out) {
    if (!outgoing_.pop(out)) return false;
    spoken_level_.apply(out);
    return true;
  }
  void received(const uint8_t *data, size_t size) {
    if (size == frame_size && !owns_mic_) incoming_.push(data, size);
  }
  bool talking() const { return owns_mic_; }

  // Hardware: stop_speaker(), speaker_free(), start_mic(), stop_mic(),
  // mic_stopped(), detector_running(), speaker_db() and play(data, size) -> accepted bytes.
  template<class Hardware> void tick(bool talk, bool connected, Hardware &hw) {
    if (talk && !owns_mic_) {
      hw.stop_speaker();
      drop_playback();
      if (hw.speaker_free() && !hw.detector_running()) {
        owns_mic_ = true;
        spoken_level_.pause();
        hw.start_mic();
        capturing_.store(true);
      }
    } else if (!talk && owns_mic_) {
      capturing_.store(false);
      owns_mic_ = false;
      hw.stop_mic();
      outgoing_.clear();
    }
    if (!connected) return drop_playback();
    if (owns_mic_ || !hw.mic_stopped()) return;
    play(hw);
  }

  template<class Hardware> void release(Hardware &hw) {
    tick(false, false, hw);
    hw.stop_speaker();
    outgoing_.clear();
    spoken_level_.reset();
  }

 private:
  template<class Hardware> void play(Hardware &hw) {
    if (!playing_ && incoming_.size() < prebuffer) return;
    playing_ = true;
    while (true) {
      if (offset_ == frame_size) {
        if (!incoming_.pop(chunk_.data())) {
          // Collect again before the next words.
          if (hw.speaker_free()) {
            playing_ = false;
            heard_level_.reset();
          }
          return;
        }
        heard_level_.apply(chunk_.data(), hw.speaker_db());
        offset_ = 0;
      }
      const size_t accepted = hw.play(chunk_.data() + offset_, frame_size - offset_);
      offset_ += std::min(accepted, frame_size - offset_);
      if (offset_ < frame_size) return;  // the speaker is full for now
    }
  }

  void drop_playback() {
    incoming_.clear();
    chunk_.fill(0);
    offset_ = frame_size;
    playing_ = false;
    heard_level_.reset();
  }

  SpokenLevel spoken_level_;
  HeardLevel heard_level_;
  FrameQueue<16> outgoing_;
  FrameQueue<25> incoming_;
  std::atomic<bool> capturing_{false};
  std::array<uint8_t, frame_size> chunk_{};
  size_t offset_{frame_size};
  bool owns_mic_{false}, playing_{false};
};

inline Audio speech;

}  // namespace akudiko_call
