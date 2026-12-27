#pragma once
#include <memory>
#include <string>
#include "bulk_cipher.h"
#include "high_pass.h"
#include "esphome/components/micro_wake_word/micro_wake_word.h"
#include "esphome/components/micro_wake_word/model_data.h"
#include "esphome/core/helpers.h"
#include "esphome/core/log.h"
#include "training.h"
#include "transfer.h"
#include "wake_source.h"

// Transfers for the wake word "Hey Akudiko", which was "Okay Akudiko" at first: loads its
// model and sends recordings, also those of the page "Filtertest".
namespace akudiko_okay {
using esphome::micro_wake_word::ModelData;
constexpr const char *model_id = "okay_akudiko";

inline akudiko_transfer::Exchange<akudiko_transfer::BulkAesGcm> exchange;
inline akudiko_transfer::Target sample_target, comparison_target;

// "version,size,cutoff,window,arena" from the integration.
struct Model {
  std::string version;
  int size{0}, cutoff{0}, window{0}, arena{0};
  bool valid{false};

  static Model parse(const std::string &info) {
    Model model;
    const size_t comma = info.find(',');
    if (comma == std::string::npos) return model;
    model.version = info.substr(0, comma);
    model.valid = std::sscanf(info.c_str() + comma, ",%d,%d,%d,%d", &model.size, &model.cutoff, &model.window,
                              &model.arena) == 4 &&
                  model.size > 8 && model.size <= 262144 && model.cutoff > 0 && model.cutoff < 256 &&
                  model.window > 0 && model.window <= 20 && model.arena >= 8000 && model.arena <= 200000;
    return model;
  }
  uint32_t number() const { return esphome::fnv1_hash(version); }
  // Recommended threshold in the steps of the setting.
  float threshold() const { return std::max(20.0f, std::min(95.0f, std::round(cutoff / 255.0f * 20.0f) * 5.0f)); }
};
inline Model expected;

inline void log_problem() { ESP_LOGW("akudiko", "Transfer failed: %s", exchange.problem()); }
inline bool begin(const akudiko_transfer::Target &target, uint8_t kind, int number, const uint8_t *content, size_t size,
                  size_t expected_size, uint32_t now) {
  const auto random = [](uint8_t *data, size_t count) { esphome::random_bytes(data, count); };
  const bool begun = exchange.begin(target, kind, uint8_t(number), content, size, expected_size, now, random);
  if (!begun) {
    log_problem();
    exchange.close();
  }
  return begun;
}
// Called regularly by the main loop.
inline void tick(uint32_t now) {
  if (!exchange.busy()) return;
  exchange.tick(now);
  if (exchange.state() == akudiko_transfer::State::failed) log_problem();
}

inline bool fetching() { return expected.valid; }
inline bool fetch(const akudiko_transfer::Target &target, const std::string &info, uint32_t now) {
  if (exchange.busy() || fetching()) return false;
  expected = Model::parse(info);
  if (expected.valid && begin(target, akudiko_transfer::model, 0, nullptr, 0, expected.size, now)) return true;
  expected.valid = false;
  return false;
}

// Hands the received model to the detector, which must not be running. "valid" tells the result.
template<class Detector> Model finish_fetch(Detector *detector) {
  Model model = expected;
  expected.valid = false;
  const bool received = exchange.state() == akudiko_transfer::State::done;
  model.valid = false;
  if (received) {
    auto data = std::make_shared<ModelData>();
    if (data->allocate(model.size)) {
      std::memcpy(data->get_write_pointer(), exchange.answer(), model.size);
      if (data->validate_and_mark_ready()) {
        akudiko_wake::okay = akudiko_wake::built_in;
        detector->remove_runtime_model(model_id);
        auto fresh = std::make_unique<esphome::micro_wake_word::WakeWordModel>(
            model_id, data, uint8_t(model.cutoff), size_t(model.window), "Hey Akudiko", std::vector<std::string>{"de"},
            size_t(model.arena));
        auto *pointer = fresh.get();
        model.valid = detector->add_runtime_model(std::move(fresh));
        if (model.valid) akudiko_wake::okay = pointer;
      }
    }
  }
  exchange.close();
  return model;
}

inline bool send_sample(int person, int situation, const uint8_t *sound, size_t size, uint32_t now) {
  akudiko_transfer::Buffer content;
  if (sample_target.host.empty() || exchange.busy() || !content.reserve(size + 1)) return false;
  content.data()[0] = uint8_t(situation);
  std::memcpy(content.data() + 1, sound, size);
  return begin(sample_target, akudiko_transfer::sample, person, content.data(), size + 1, 1, now);
}

// The speech recognition shall get the same sound as from the voice assistant, see voice_filter.h.
inline bool send_sentence(int number, const uint8_t *sound, size_t size, uint32_t now) {
  akudiko_transfer::Buffer content;
  if (comparison_target.host.empty() || exchange.busy() || !content.reserve(size)) return false;
  std::memcpy(content.data(), sound, size);
  akudiko_voice::HighPass().apply(reinterpret_cast<int16_t *>(content.data()), size / 2);
  return begin(comparison_target, akudiko_transfer::comparison, number, content.data(), size, 1, now);
}

// Fetches a sentence that was sent before, now with a level of the noise filter.
inline bool fetch_sentence(int number, int level, size_t size, uint32_t now) {
  const uint8_t content = uint8_t(level);
  return !comparison_target.host.empty() && !exchange.busy() &&
         begin(comparison_target, akudiko_transfer::playback, number, &content, 1, size, now);
}
}  // namespace akudiko_okay
