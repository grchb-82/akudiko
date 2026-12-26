#pragma once

// Forecast of the views "Stunden" and "Tage", sent by the integration, and the
// operation of the weather page. No device state, no drawing.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <string>
#include <vector>
#include "weather.h"

namespace akudiko_weather {
constexpr size_t scan_hours = 24, most_days = 6;

struct HourValue {
  int hour{0};
  Condition condition{Condition::unknown};
  float temperature{0}, rain{NAN};       // °C and millimetres, rain may be unknown
};
struct DayValue {
  int weekday{0};                        // 0 = Monday
  Condition condition{Condition::unknown};
  float high{0}, low{0}, rain{NAN};
};

// Whole number of tenths; empty is allowed for unknown values only.
inline bool parse_tenths(const std::string &text, float &value, bool optional = false) {
  value = NAN;
  if (text.empty()) return optional;
  char *end = nullptr;
  const long tenths = std::strtol(text.c_str(), &end, 10);
  if (*end || tenths < -999 || tenths > 999) return false;
  value = tenths / 10.0f;
  return true;
}

// "first hour|24 letters|temperatures|rain", numbers in tenths and separated by commas.
inline std::vector<HourValue> parse_hours(const std::string &text) {
  const auto fields = split(text, '|');
  int first;
  if (fields.size() != 4 || !akudiko_location::number(fields[0], first) || first > 23 || fields[1].size() != scan_hours)
    return {};
  const auto temperatures = split(fields[2], ','), rain = split(fields[3], ',');
  if (temperatures.size() != scan_hours || rain.size() != scan_hours) return {};
  std::vector<HourValue> result(scan_hours);
  for (size_t i = 0; i < scan_hours; ++i) {
    result[i].hour = (first + int(i)) % 24;
    if (!parse_condition(fields[1].substr(i, 1), result[i].condition) ||
        !parse_tenths(temperatures[i], result[i].temperature) || !parse_tenths(rain[i], result[i].rain, true)) return {};
  }
  return result;
}

// "weekday,letter,high,low,rain;..." for the days after today.
inline std::vector<DayValue> parse_days(const std::string &text) {
  std::vector<DayValue> result;
  if (text.empty()) return result;
  for (const auto &entry : split(text, ';')) {
    const auto fields = split(entry, ',');
    DayValue day;
    if (fields.size() != 5 || result.size() == most_days || !akudiko_location::number(fields[0], day.weekday) ||
        day.weekday > 6 || !parse_condition(fields[1], day.condition) || !parse_tenths(fields[2], day.high) ||
        !parse_tenths(fields[3], day.low) || !parse_tenths(fields[4], day.rain, true)) return {};
    result.push_back(day);
  }
  return result;
}

// Horizontal position of the hours in the scan field, for drawing and touch.
constexpr int scan_left = 81, scan_step = 4;
constexpr int scan_column(int index) { return scan_left + index * scan_step; }

enum class Page { now, hours, days };

class Pages {
 public:
  std::vector<HourValue> hours;
  std::vector<DayValue> days;

  Page shown() const { return static_cast<Page>(shown_); }
  int chosen() const { return chosen_ < int(hours.size()) ? chosen_ : -1; }   // tapped hour or -1

  void turn(int step, uint32_t now) {
    shown_ = (shown_ + step + 3) % 3;
    chosen_ = -1;
    touched_ = now;
  }
  // A finger is wider than an hour: a tap next to the line moves it by one hour.
  void tap(int x, int y, uint32_t now) {
    touched_ = now;
    if (shown() != Page::hours || hours.empty() || y < 52 || y >= 195) return;
    const int last = int(hours.size()) - 1;
    if (x > scan_column(last) + 5) {
      chosen_ = -1;
      return;
    }
    const int distance = x - scan_column(std::max(0, chosen()));
    if (chosen() >= 0 && std::abs(distance) <= nearby) chosen_ += distance < 0 ? -1 : 1;
    else chosen_ = int(std::lround(float(x - scan_left) / scan_step));
    chosen_ = std::max(0, std::min(last, chosen_));
  }
  void tick(uint32_t now) {
    if (chosen_ >= 0 && now - touched_ >= symbols_ms) chosen_ = -1;
    if (shown_ && now - touched_ >= page_ms) leave();
  }
  void leave() {
    shown_ = 0;
    chosen_ = -1;
  }

 private:
  static constexpr int nearby = 14;
  static constexpr uint32_t symbols_ms = 15000, page_ms = 120000;
  int shown_{0}, chosen_{-1};
  uint32_t touched_{0};
};
inline Pages forecast;
}  // namespace akudiko_weather
