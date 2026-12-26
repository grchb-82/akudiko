#pragma once
#include <string>
#include "esphome/components/micro_wake_word/micro_wake_word.h"

// Tells which wake word model has responded. The two models for "Computer" report the
// same word; only newer ESPHome versions pass on the model as well.
namespace akudiko_wake {
using esphome::micro_wake_word::WakeWordModel;

// Models of "Hey Akudiko": the one of the firmware, and the one in use, which can be a
// newer one from the integration. Both are set at the start of the device.
inline WakeWordModel *built_in = nullptr, *okay = nullptr;

class Detection {
 public:
  template<class Detector>
  void follow(Detector *detector, WakeWordModel *german, WakeWordModel *english, WakeWordModel *akudiko) {
    german_ = german;
    english_ = english;
    built_in = okay = akudiko;
    const auto received = [this](const auto &event) {
      word_ = event.wake_word;
      average_ = event.average_probability;
    };
    if constexpr (requires { detector->add_on_wake_word_detected_callback(received); })
      detector->add_on_wake_word_detected_callback(received);
  }
  bool is_okay() const { return word_ && word_ == &okay->get_wake_word(); }
  std::string text() const {
    const bool german = word_ ? word_ == &german_->get_wake_word() : german_->is_enabled();
    const bool english = word_ ? word_ == &english_->get_wake_word() : english_->is_enabled();
    const char *model = is_okay() ? "Hey Akudiko" : german && english ? "Deutsch oder Englisch"
                                                     : german ? "Deutsch" : "Englisch";
    if (!word_) return model;
    return std::string(model) + ", " + std::to_string(average_ * 100 / 255) + " %";
  }

 private:
  WakeWordModel *german_{nullptr}, *english_{nullptr};
  const std::string *word_{nullptr};
  int average_{0};
};
inline Detection detection;
}  // namespace akudiko_wake
