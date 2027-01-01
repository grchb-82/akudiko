#pragma once
#include <algorithm>
#include <cmath>
#include <cstddef>

// Charge of the built-in lithium cell, estimated from its voltage. While it is
// being charged the voltage is higher and the result therefore too high.
namespace akudiko_battery {

struct Point {
  float volts, percent;
};
constexpr Point curve[] = {{3.30f, 0},  {3.50f, 5},  {3.65f, 12}, {3.70f, 20}, {3.75f, 32}, {3.80f, 45}, {3.85f, 55},
                           {3.90f, 64}, {3.95f, 71}, {4.00f, 77}, {4.05f, 83}, {4.10f, 91}, {4.15f, 100}};
constexpr size_t points = sizeof(curve) / sizeof(curve[0]);
constexpr float no_cell = 2.5f;  // a connected cell never has a lower voltage
constexpr float powered = 4.10f;  // with USB and a full cell the voltage stays above it

// Whether the cell supplies the device or is still being charged. The board has no signal for USB.
inline bool in_use(float volts) { return std::isfinite(volts) && volts >= no_cell && volts < powered; }

// NAN without a usable measurement.
inline float percent(float volts) {
  if (!std::isfinite(volts) || volts < no_cell) return NAN;
  if (volts <= curve[0].volts) return curve[0].percent;
  for (size_t i = 1; i < points; ++i) {
    if (volts > curve[i].volts) continue;
    const Point &low = curve[i - 1], &high = curve[i];
    return std::round(low.percent + (volts - low.volts) / (high.volts - low.volts) * (high.percent - low.percent));
  }
  return 100.0f;
}

// Charge for the clock, which shows it only while the cell supplies the device.
constexpr int low_percent = 20;    // from here on it is shown in red
constexpr int quarters = 4;        // cells of the display
inline int lit_quarters(int percent) {
  return percent <= 0 ? 0 : std::max(1, std::min(quarters, (percent + 12) / 25));
}

class Monitor {
 public:
  // Called with each measurement. The middle one of three hides short drops under load.
  void add(float volts) {
    if (!std::isfinite(volts) || volts < no_cell) {
      count_ = 0;
      shown_ = -1;
      return;
    }
    recent_[count_++ % 3] = volts;
    const float middle = count_ < 3 ? volts : std::max(std::min(recent_[0], recent_[1]),
                                                       std::min(std::max(recent_[0], recent_[1]), recent_[2]));
    // Between both limits nothing changes, so that the display does not come and go.
    if (middle >= powered) shown_ = -1;
    else if (shown_ >= 0 || middle < powered - margin) shown_ = int(percent(middle));
  }
  // Percent, or -1 while the device is supplied by USB or nothing is known.
  int shown() const { return shown_; }

 private:
  static constexpr float margin = 0.02f;
  float recent_[3]{};
  unsigned count_{0};
  int shown_{-1};
};
inline Monitor monitor;
}  // namespace akudiko_battery
