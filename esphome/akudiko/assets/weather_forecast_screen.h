#pragma once
#include "weather_forecast.h"
#include "weather_screen.h"

// Views "Stunden" (sensor scan) and "Tage" (blocks) of the weather page. Only drawing.
namespace akudiko_screens {
class ForecastScreen : public WeatherScreen {
 public:
  ForecastScreen(Display &it, const Fonts &fonts, const State &state, const akudiko_weather::Weather &weather,
                 const akudiko_weather::Pages &pages)
      : WeatherScreen(it, fonts, state, weather), h_(pages.hours), d_(pages.days), p_(pages) {}

  void draw() {
    if (p_.shown() == akudiko_weather::Page::now) return WeatherScreen::draw();
    const bool hours = p_.shown() == akudiko_weather::Page::hours;
    frame(standard_palette, "WETTER", s_.time_valid ? format("%02d.%02d.", s_.day, s_.month) : "", twin_angles ? "" : clock());
    if (twin_angles) twin_key(akudiko_twin::second_key, hours ? "JETZT" : "SCAN", color_->primary);
    segment_labels(reduced ? "" : hours ? "24 H" : "°C", hours ? "SCAN" : "TAGE");
    if (!s_.online || (hours ? h_.empty() : d_.empty())) {
      heading(hours ? "24 STUNDEN" : "VORSCHAU");
      return words(!s_.online ? "HA OFFLINE" : w_.message.empty() ? "KEINE DATEN" : upper(w_.message));
    }
    return hours ? scan() : days();
  }

 private:
  float rain_at(int hour) const override {
    for (const auto &value : h_)
      if (value.hour == hour) return value.rain;
    return NAN;
  }

  static constexpr int top = 84, floor = 170, curve_top = 90, curve_bottom = 150;

  static std::string number(float value) {
    const int whole = int(std::lround(value));
    return (whole < 0 ? "−" : "") + std::to_string(std::abs(whole));
  }
  static std::string degrees_text(float value) { return number(value) + "°"; }
  static bool wet(float rain) { return std::isfinite(rain) && rain >= 0.05f; }
  // Sum of the known amounts; empty if the source supplies none.
  template<class List> static std::string rain_text(const List &list) {
    float total = 0;
    bool known = false;
    for (const auto &entry : list) {
      if (!std::isfinite(entry.rain)) continue;
      total += entry.rain;
      known = true;
    }
    if (!known) return "";
    return total < 0.05f ? "KEIN REGEN" : (total < 9.95f ? decimal(total) : number(total)) + " MM";
  }
  Color tone(float value) const {
    if (reduced) return color_->value;
    return value < 0 ? color_->accent : value < 8 ? color_->label : value < 18 ? color_->value
           : value < 27 ? color_->primary : offline;
  }

  // ---- 24 hours ----------------------------------------------------------------
  void scan() {
    using akudiko_weather::scan_column;
    size_t warm = 0, cold = 0;
    for (size_t i = 0; i < h_.size(); ++i) {
      if (h_[i].temperature > h_[warm].temperature) warm = i;
      if (h_[i].temperature < h_[cold].temperature) cold = i;
    }
    // The scale ends at full steps of five degrees and covers at least ten.
    low_ = int(std::floor(h_[cold].temperature / 5)) * 5;
    high_ = std::max(low_ + 10, int(std::ceil(h_[warm].temperature / 5)) * 5);
    const int chosen = p_.chosen();
    if (chosen < 0) heading("TEMPERATUR", rain_text(h_));
    else {
      // With two angles the symbols take the place of the heading.
      if (twin_angles) akudiko_twin::header.draw(it_, ground);
      for (int i = 0; i < 6; ++i) icon(h_[i * 4 + 2].condition, scan_column(i * 4 + 2) - 2, twin_angles ? 36 : 66, 7);
    }
    ruler();
    field();
    if (chosen >= 0) return values(chosen);
    dot(warm, color_->primary);
    dot(cold, color_->accent);
    readout(88, "MAX", degrees_text(h_[warm].temperature), color_->primary);
    readout(134, "MIN", degrees_text(h_[cold].temperature), color_->accent);
  }
  int level(float value) const {
    return curve_bottom - int(std::lround((value - low_) / float(high_ - low_) * (curve_bottom - curve_top)));
  }
  // One line for each degree as long as they can be counted, otherwise every five degrees.
  void ruler() {
    using akudiko_weather::scan_column;
    const int range = high_ - low_, step = range <= 15 ? 1 : 5, named = range <= 25 ? 5 : 10;
    for (int value = low_; value <= high_; value += step) {
      const int y = level(value);
      const bool major = value % 5 == 0;
      it_.filled_rectangle(major ? 68 : 72, y, major ? 9 : 5, 1, major ? color_->label : inactive);
      if (value % named) continue;
      text(66, y + 5, font_.label, color_->label, TextAlign::BASELINE_RIGHT, number(value));
      for (int x = scan_column(0) + 2; x < scan_column(23); x += 8) it_.filled_rectangle(x, y, 2, 1, color_->bar_off);
    }
    // One line for each hour below, a longer one every six hours.
    for (size_t i = 0; i < h_.size(); ++i) {
      const bool major = h_[i].hour % 6 == 0;
      it_.filled_rectangle(scan_column(i), floor + 3, 1, major ? 5 : 2, major ? color_->detail : inactive);
      if (major)
        text(scan_column(i), 191, font_.label, color_->detail, TextAlign::BASELINE_CENTER, format("%02d", h_[i].hour));
    }
  }
  void field() {
    using akudiko_weather::scan_column;
    for (const bool right_side : {false, true}) {
      const int x = right_side ? scan_column(23) + 3 : scan_column(0) - 3, inwards = right_side ? x - 6 : x;
      it_.filled_rectangle(x, top, 2, 9, color_->primary);
      it_.filled_rectangle(inwards, top, 8, 2, color_->primary);
      it_.filled_rectangle(x, floor - 7, 2, 9, color_->primary);
      it_.filled_rectangle(inwards, floor, 8, 2, color_->primary);
    }
    constexpr float full_rain = 3.0f;       // millimetres in one hour that fill a bar
    for (size_t i = 0; i < h_.size(); ++i) {
      const int x = scan_column(i);
      for (int y = level(h_[i].temperature) + 6; y < floor - 3; y += 3)
        it_.draw_pixel_at(x, y, tone(h_[i].temperature));
      if (!wet(h_[i].rain)) continue;
      const int height = std::max(2, int(std::lround(std::min(1.0f, h_[i].rain / full_rain) * 17)));
      it_.filled_rectangle(x - 2, floor - 2 - height, akudiko_weather::scan_step - 1, height, water);
    }
    for (size_t i = 0; i + 1 < h_.size() && reduced; ++i)
      akudiko_smooth::line(it_, scan_column(i), level(h_[i].temperature), scan_column(i + 1), level(h_[i + 1].temperature),
                           2.5f, color_->bar, ground);
    for (size_t i = 0; i + 1 < h_.size() && !reduced; ++i)
      for (int offset = -1; offset <= 1; ++offset)
        it_.line(scan_column(i), level(h_[i].temperature) + offset, scan_column(i + 1),
                 level(h_[i + 1].temperature) + offset, color_->bar);
  }
  void dot(size_t index, Color color) {
    const int x = akudiko_weather::scan_column(index), y = level(h_[index].temperature);
    if (reduced) return disc(x, y, 4.5f, signal_color);
    it_.filled_circle(x, y, 4, ground);
    it_.filled_circle(x, y, 3, color);
  }
  void readout(int y, const char *name, const std::string &value, Color color) {
    it_.filled_rectangle(181, y, 4, 38, color);
    text(188, y + 11, font_.label, color, TextAlign::BASELINE_LEFT, name);
    text(188, y + 36, font_.value, color_->value, TextAlign::BASELINE_LEFT, value);
  }
  void values(int index) {
    const auto &hour = h_[index];
    const int x = akudiko_weather::scan_column(index);
    it_.filled_rectangle(x, top, 1, floor - top + 2, offline);
    it_.filled_triangle(x - 4, top - 5, x + 4, top - 5, x, top, offline);
    dot(index, offline);
    it_.filled_rectangle(181, 84, 4, ringed ? 72 : 88, offline);
    text(188, 95, font_.label, offline, TextAlign::BASELINE_LEFT, format("%02d UHR", hour.hour));
    icon(hour.condition, 201, 112, 11);
    text(188, 149, font_.value, color_->value, TextAlign::BASELINE_LEFT, degrees_text(hour.temperature));
    if (std::isfinite(hour.rain))
      text(ringed ? 220 : reduced ? 186 : 188, 170, font_.label, water, ringed ? TextAlign::BASELINE_RIGHT : TextAlign::BASELINE_LEFT,
           !wet(hour.rain) ? "0 MM" : (hour.rain < 9.95f ? decimal(hour.rain) : number(hour.rain)) + " MM");
  }

  // ---- Days ----------------------------------------------------------------------
  void days() {
    constexpr int column = 25, base = 149;
    float warm = d_[0].high, cold = d_[0].high;
    for (const auto &day : d_) {
      warm = std::max(warm, day.high);
      cold = std::min(cold, day.high);
    }
    // Nearly equal days stay nearly equally high.
    const float span = std::max(6.0f, warm - cold), from = (warm + cold - span) / 2;
    heading(format("%d TAGE", int(d_.size())), rain_text(d_));
    for (size_t i = 0; i < d_.size(); ++i) {
      const auto &day = d_[i];
      const int x = 60 + int(i) * column, height = 20 + int(std::lround((day.high - from) / span * 30));
      const Color color = tone(day.high);
      block(x, base - height, 22, height, color);
      text(x + 19, base - 3, font_.label, ground, TextAlign::BASELINE_RIGHT, number(day.high), color);
      icon(day.condition, x + 11, base - height - 11, 8);
      text(x + 19, 163, font_.label, color_->accent, TextAlign::BASELINE_RIGHT, number(day.low));
      const int lit = !wet(day.rain) ? 0 : day.rain < 1 ? 1 : day.rain < 5 ? 2 : day.rain < 15 ? 3 : 4;
      for (int part = 0; part < 4; ++part)
        it_.filled_rectangle(x + part * 6, 167, 4, 6, part < lit ? water : color_->bar_off);
      text(x + 11, 190, font_.label, color_->value, TextAlign::BASELINE_CENTER, weekday_name(day.weekday));
    }
  }
  // Rounded at the top.
  void block(int x, int y, int width, int height, Color color) {
    if (reduced) return it_.filled_rectangle(x, y, width, height, color);
    constexpr int radius = 5;
    it_.filled_rectangle(x, y + radius, width, height - radius, color);
    it_.filled_rectangle(x + radius, y, width - 2 * radius, radius, color);
    it_.filled_circle(x + radius, y + radius, radius, color);
    it_.filled_circle(x + width - radius - 1, y + radius, radius, color);
  }

  const std::vector<akudiko_weather::HourValue> &h_;
  const std::vector<akudiko_weather::DayValue> &d_;
  const akudiko_weather::Pages &p_;
  int low_{0}, high_{10};
};
}  // namespace akudiko_screens
