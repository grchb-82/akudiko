#pragma once
#include <atomic>
#include <cstring>
#include <span>
#include <vector>
#include "esphome/components/microphone/microphone.h"
#include "esphome/components/microphone/microphone_source.h"
#include "high_pass.h"

// The microphone with the high-pass filter, as the detector of the wake words and the voice
// assistant hear it. Calls and the microphone test keep the original sound.
namespace akudiko_voice {
using esphome::microphone::AudioCapture;

class FilteredMicrophone : public esphome::microphone::Microphone {
 public:
  void attach(Microphone *original) {
    original_ = original;
    // Runs on the task of the microphone.
    original->add_data_callback([this](const AudioCapture &capture) {
      if (listeners_.load() == 0) return;
      if (fresh_.exchange(false)) filter_.reset();
      samples_.resize(capture.data.size() / sizeof(int16_t));
      const std::span<uint8_t> bytes(reinterpret_cast<uint8_t *>(samples_.data()), samples_.size() * sizeof(int16_t));
      std::memcpy(bytes.data(), capture.data.data(), bytes.size());
      filter_.apply(samples_.data(), samples_.size());
      this->publish_audio_(bytes, capture.stream_info, capture.capture_time_us);
    });
  }
  // The detector calls both from its own task, so they only count.
  void start() override {
    if (listeners_.fetch_add(1) == 0) fresh_ = true;
    original_->start();
  }
  void stop() override {
    listeners_.fetch_sub(1);
    original_->stop();
  }
  // Called regularly by the main loop, because the original starts and stops with a delay.
  void follow() {
    const auto info = original_->get_audio_stream_info();
    if (info != this->audio_stream_info_) this->audio_stream_info_ = info;
    this->state_ = listeners_.load() == 0 ? esphome::microphone::STATE_STOPPED
                   : original_->is_running() ? esphome::microphone::STATE_RUNNING : esphome::microphone::STATE_STARTING;
  }

 private:
  Microphone *original_{nullptr};
  HighPass filter_;
  std::vector<int16_t> samples_;
  std::atomic<int> listeners_{0};
  std::atomic<bool> fresh_{false};
};

inline FilteredMicrophone microphone;
// 16 bit without additional gain. A source passes sound on only between its start and stop,
// and counts for the microphone at most once.
inline esphome::microphone::MicrophoneSource detector_source{&microphone, 16, 1, false};
inline esphome::microphone::MicrophoneSource assistant_source{&microphone, 16, 1, false};

// Before both are set up: give them the filtered sound instead of the original.
template<class Detector, class Assistant>
void install(Detector *detector, Assistant *assistant, esphome::microphone::Microphone *original) {
  microphone.attach(original);
  detector_source.add_channel(0);
  assistant_source.add_channel(0);
  detector->set_microphone_source(&detector_source);
  assistant->set_microphone_source(&assistant_source);
}
}  // namespace akudiko_voice
