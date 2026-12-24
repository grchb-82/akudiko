#pragma once

#include <algorithm>
#include <cmath>

namespace akudiko_screens {
// Two digits of the year, followed by the elapsed share of the year (0 to 999.9).
// The formula of the series counts from 2323 and would be negative today.
inline float stardate(int year, int day_of_year, int hour, int minute) {
  const bool leap = (year % 4 == 0 && year % 100 != 0) || year % 400 == 0;
  const double days = day_of_year - 1 + (hour * 60 + minute) / 1440.0;
  const double share = std::min(999.9, std::round(days / (leap ? 366 : 365) * 10000.0) / 10.0);
  return static_cast<float>(year % 100 * 1000 + share);
}
}  // namespace akudiko_screens
