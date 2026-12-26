#pragma once

// Presets of the thermostat: names for the display and operation of the page to
// choose one. No drawing.
#include <algorithm>
#include <cstdint>
#include <string>
#include <vector>
#include "lcars.h"

namespace akudiko_room {
// Short German name; other presets keep their own.
inline std::string preset_name(const std::string &preset) {
  static constexpr const char *names[][2] = {
    {"none", "OHNE"}, {"eco", "ECO"}, {"comfort", "KOMFORT"}, {"away", "ABWESEND"}, {"boost", "BOOST"},
    {"sleep", "SCHLAF"}, {"home", "ZUHAUSE"}, {"activity", "AKTIV"}, {"frost", "FROST"},
    {"frost_protection", "FROST"}, {"manual", "MANUELL"}, {"schedule", "PLAN"}, {"holiday", "URLAUB"}};
  std::string key = preset;
  for (char &c : key) if (c >= 'A' && c <= 'Z') c += 'a' - 'A';
  for (const auto &name : names)
    if (key == name[0]) return name[1];
  std::replace(key.begin(), key.end(), '_', ' ');
  return key;
}

class PresetMenu {
 public:
  bool open() const { return open_; }
  void show(uint32_t now) {
    open_ = true;
    opened_ = now;
  }
  void close() { open_ = false; }
  void tick(uint32_t now) { if (open_ && now - opened_ >= timeout_ms) close(); }

  // Two columns; up to six buttons are higher than eight.
  static akudiko_lcars::Box box(size_t index, size_t count) {
    const int rows = count > 6 ? 4 : 3, pitch = rows == 4 ? 28 : 37;
    return {60 + int(index % 2) * 77, 78 + int(index / 2) * pitch, 73, pitch - 4};
  }
  static int hit(int x, int y, size_t count) {
    for (size_t i = 0; i < count; ++i)
      if (box(i, count).contains(x, y, akudiko_lcars::touch_margin / 2)) return int(i);
    return -1;
  }
  std::string wanted;                    // preset that waits for its confirmation

 private:
  static constexpr uint32_t timeout_ms = 20000;
  bool open_{false};
  uint32_t opened_{0};
};
inline PresetMenu preset_menu;
}  // namespace akudiko_room
