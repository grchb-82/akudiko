#pragma once
#include "esphome/core/log.h"
#include "esphome/core/preferences.h"

// Permanent memory for doorbell_memory.h.
namespace akudiko_doorbell {
struct Flash {
  template<class T> bool load(uint32_t place, T &object) {
    return esphome::global_preferences->make_preference<T>(place).load(&object);
  }
  template<class T> void save(uint32_t place, const T &object) {
    if (!esphome::global_preferences->make_preference<T>(place).save(&object) || !esphome::global_preferences->sync())
      ESP_LOGW("akudiko", "What was learnt of the doorbell could not be stored");
  }
};
inline Flash flash;
}  // namespace akudiko_doorbell
