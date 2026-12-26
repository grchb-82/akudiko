#pragma once

// Per-device room sources. Bind once per boot, using the configuration saved
// locally. This avoids accumulating native API subscriptions as users edit IDs.
// This helper is independent of ESPHome for host-side regression tests.
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <string>
#include <limits>
#include <vector>

namespace akudiko_room {
constexpr size_t max_entity_id_length = 100;
inline float unknown() { return std::numeric_limits<float>::quiet_NaN(); }

inline bool valid_entity(const std::string &value, const char *domain) {
  if (value.empty()) return true;  // optional source
  const std::string prefix = std::string(domain) + ".";
  if (value.size() <= prefix.size() || value.size() > max_entity_id_length ||
      value.compare(0, prefix.size(), prefix) != 0) return false;
  for (size_t i = prefix.size(); i < value.size(); ++i) {
    const char c = value[i];
    if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_')) return false;
  }
  return true;
}
inline bool valid_config(const std::string &sensor, const std::string &thermostat) {
  return valid_entity(sensor, "sensor") && valid_entity(thermostat, "climate");
}
inline float parse_value(const std::string &value) {
  if (value.empty()) return unknown();
  char *end = nullptr;
  const float parsed = std::strtof(value.c_str(), &end);
  return end != value.c_str() && end == value.c_str() + value.size() &&
         std::isfinite(parsed) ? parsed : unknown();
}

constexpr size_t most_presets = 8;       // as MAX_PRESETS in const.py of the integration

// Home Assistant sends a list as text, e.g. "['none', 'eco']".
inline std::vector<std::string> parse_presets(const std::string &text) {
  std::vector<std::string> result;
  for (size_t begin = text.find_first_of("'\""); begin != std::string::npos && result.size() < most_presets;
       begin = text.find_first_of("'\"", begin)) {
    const size_t end = text.find(text[begin], begin + 1);
    if (end == std::string::npos) break;
    result.push_back(text.substr(begin + 1, end - begin - 1));
    begin = end + 1;
  }
  return result;
}

enum class Power { unknown, off, on };
enum class Field { sensor_temperature, climate_temperature, target, minimum, maximum, step, mode, preset, presets };
struct Values {
  float sensor_temperature{unknown()}, climate_temperature{unknown()}, target{unknown()},
        minimum{unknown()}, maximum{unknown()}, step{unknown()};
  std::string mode;
  std::string preset;                    // active preset, empty if unknown
  std::vector<std::string> presets;      // all presets in the order of Home Assistant
  Power power{Power::unknown};
  float actual() const { return std::isfinite(sensor_temperature) ? sensor_temperature : climate_temperature; }
};

class RoomClimate {
 public:
  // Deliberately immutable after setup: API subscription pointers remain valid.
  bool initialize(const std::string &sensor, const std::string &thermostat) {
    if (initialized_) return false;
    initialized_ = true;
    if (!valid_config(sensor, thermostat)) return false;
    sensor_ = sensor;
    thermostat_ = thermostat;
    return true;
  }
  const std::string &sensor() const { return sensor_; }
  const std::string &thermostat() const { return thermostat_; }
  const Values &values() const { return values_; }
  bool matches(const std::string &sensor, const std::string &thermostat) const {
    return initialized_ && valid_config(sensor, thermostat) && sensor == sensor_ && thermostat == thermostat_;
  }
  bool configured() const { return !sensor_.empty() || !thermostat_.empty(); }
  void clear() { values_ = Values{}; }

  template<class Subscribe>
  void bind(Subscribe subscribe) {
    if (!initialized_ || bound_) return;
    bound_ = true;
    if (!sensor_.empty()) subscribe(sensor_.c_str(), nullptr, Field::sensor_temperature);
    if (thermostat_.empty()) return;
    subscribe(thermostat_.c_str(), "current_temperature", Field::climate_temperature);
    subscribe(thermostat_.c_str(), "temperature", Field::target);
    subscribe(thermostat_.c_str(), "min_temp", Field::minimum);
    subscribe(thermostat_.c_str(), "max_temp", Field::maximum);
    subscribe(thermostat_.c_str(), "target_temp_step", Field::step);
    subscribe(thermostat_.c_str(), nullptr, Field::mode);
    subscribe(thermostat_.c_str(), "preset_mode", Field::preset);
    subscribe(thermostat_.c_str(), "preset_modes", Field::presets);
  }
  void receive(Field field, const std::string &value) {
    if (field == Field::mode) {
      values_.mode = (value == "heat" || value == "cool" || value == "auto" || value == "heat_cool") ? value : "";
      values_.power = value.empty() || value == "unknown" || value == "unavailable" ? Power::unknown
                      : value == "off" ? Power::off : Power::on;
      return;
    }
    if (field == Field::preset) {
      values_.preset = value == "None" || value == "unknown" || value == "unavailable" ? "" : value;
      return;
    }
    if (field == Field::presets) {
      values_.presets = parse_presets(value);
      return;
    }
    const float v = parse_value(value);
    switch (field) {
      case Field::sensor_temperature: values_.sensor_temperature = v; break;
      case Field::climate_temperature: values_.climate_temperature = v; break;
      case Field::target: values_.target = v; break;
      case Field::minimum: values_.minimum = v; break;
      case Field::maximum: values_.maximum = v; break;
      case Field::step: values_.step = v; break;
      default: break;
    }
  }
  bool adjustable() const {
    return !thermostat_.empty() && !values_.mode.empty() && std::isfinite(values_.target) && lower() < upper();
  }
  // Same rule as in policy.py of the integration.
  float proposed_target(int direction) const {
    if ((direction != -1 && direction != 1) || !adjustable()) return unknown();
    const float current = values_.target;
    const float step = std::isfinite(values_.step) && values_.step > 0.0f ? values_.step : 0.5f;
    float proposed = std::round((current + direction * step) * 100.0f) / 100.0f;
    // From outside, e.g. frost protection at 4.5 °C, the nearest limit is reached first.
    if (current < lower() && direction > 0) proposed = std::max(lower(), proposed);
    if (current > upper() && direction < 0) proposed = std::min(upper(), proposed);
    if (proposed < lower() - 0.001f || proposed > upper() + 0.001f) return unknown();
    return proposed;
  }
  const char *status(const std::string &sensor, const std::string &thermostat, bool online) const {
    if (!valid_config(sensor, thermostat)) return "Ungueltige Entity-ID";
    if (!matches(sensor, thermostat)) return "Zuordnung uebernehmen";
    if (!configured()) return "Nicht zugeordnet";
    if (!online) return "HA offline";
    if (!std::isfinite(values_.actual()) && !std::isfinite(values_.target)) return "Warte auf Messwerte";
    return "Aktiv";
  }
 private:
  float lower() const { return std::isfinite(values_.minimum) ? std::max(5.0f, values_.minimum) : 5.0f; }
  float upper() const { return std::isfinite(values_.maximum) ? std::min(30.0f, values_.maximum) : 30.0f; }

  std::string sensor_, thermostat_;
  Values values_;
  bool initialized_{false}, bound_{false};
};
inline RoomClimate controller;
}  // namespace akudiko_room
