#pragma once

// Weather data sent by the integration. Pure parsing without device state.
// A malformed message yields an empty result, never a partly filled one.
#include <cstdint>
#include <string>
#include <vector>
#include "location.h"

namespace akudiko_weather {
using akudiko_location::split;

// Transferred as a letter, "a" = clear_night. Same order as CONDITIONS in
// forecast.py; "-" is an unknown condition.
enum class Condition { clear_night, cloudy, exceptional, fog, hail, lightning, lightning_rainy, partly_cloudy,
                       pouring, rainy, snowy, snowy_rainy, sunny, windy, windy_variant, unknown };
struct Temperature {
  bool valid{false};
  int degrees{0};
};
struct Hour {
  int hour{0};
  Condition condition{Condition::unknown};
  Temperature temperature;
};
// "condition|temperature|hour,condition,temperature;...|condition,high,low"
// or "!message" if there is nothing to show. Missing temperatures are empty.
struct Weather {
  std::string message;
  bool valid{false};
  Condition condition{Condition::unknown};
  Temperature temperature;
  std::vector<Hour> hours;              // at most five
  Condition tomorrow{Condition::unknown};
  Temperature high, low;
};
constexpr size_t max_hours = 5;

inline bool parse_condition(const std::string &text, Condition &condition) {
  if (text == "-") {
    condition = Condition::unknown;
    return true;
  }
  if (text.size() != 1 || text[0] < 'a' || text[0] >= 'a' + int(Condition::unknown)) return false;
  condition = static_cast<Condition>(text[0] - 'a');
  return true;
}
inline bool parse_temperature(const std::string &text, Temperature &temperature) {
  temperature = {};
  if (text.empty()) return true;
  const bool negative = text[0] == '-';
  int value;
  if (!akudiko_location::number(text.substr(negative ? 1 : 0), value) || value > 199) return false;
  temperature = {true, negative ? -value : value};
  return true;
}

inline Weather parse(const std::string &text) {
  Weather result;
  if (text.empty()) return result;
  if (text[0] == '!') {
    result.message = text.substr(1);
    return result;
  }
  const auto fields = split(text, '|');
  if (fields.size() != 4 || !parse_condition(fields[0], result.condition) ||
      !parse_temperature(fields[1], result.temperature)) return {};
  if (!fields[2].empty()) {
    for (const auto &entry : split(fields[2], ';')) {
      const auto parts = split(entry, ',');
      Hour hour;
      if (parts.size() != 3 || result.hours.size() == max_hours || !akudiko_location::number(parts[0], hour.hour) ||
          hour.hour > 23 || !parse_condition(parts[1], hour.condition) ||
          !parse_temperature(parts[2], hour.temperature)) return {};
      result.hours.push_back(hour);
    }
  }
  const auto day = split(fields[3], ',');
  if (day.size() != 3 || !parse_condition(day[0], result.tomorrow) || !parse_temperature(day[1], result.high) ||
      !parse_temperature(day[2], result.low)) return {};
  result.valid = true;
  return result;
}
inline Weather current;
}  // namespace akudiko_weather
