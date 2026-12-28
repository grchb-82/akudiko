#pragma once
#include "screens.h"
#include "weather.h"

// Weather page: now, the next five hours and tomorrow. Only drawing.
namespace akudiko_screens {
using akudiko_weather::Condition;
using akudiko_weather::Temperature;

class WeatherScreen : public Screen {
 public:
  WeatherScreen(Display &it, const Fonts &fonts, const State &state, const akudiko_weather::Weather &weather)
      : Screen(it, fonts, state), w_(weather) {}

  void draw() {
    frame(standard_palette, "WETTER", s_.time_valid ? format("%02d.%02d.", s_.day, s_.month) : "", twin_angles ? "" : clock());
    if (twin_angles) twin_key(akudiko_twin::second_key, "TAGE", color_->primary);
    segment_labels("", "JETZT");
    if (!s_.online || !w_.valid) {
      heading("WETTER");
      return words(!s_.online ? "HA OFFLINE" : w_.message.empty() ? "WARTE AUF HA" : upper(w_.message));
    }
    if (ringed) return ring_now();
    heading(name(w_.condition));
    if (twin_angles) return rows();
    icon(w_.condition, 76, 93, 14);
    text(100, 105, font_.title, color_->value, TextAlign::BASELINE_LEFT, degrees(w_.temperature));
    hours();
    text(left, 184, font_.label, color_->label, TextAlign::BASELINE_LEFT, "MORGEN");
    icon(w_.tomorrow, 122, 177, 9);
    text(right + 10, 184, font_.value, color_->value, TextAlign::BASELINE_RIGHT, degrees(w_.high) + " / " + degrees(w_.low));
  }

 protected:
  // Without a frame the symbols are drawn in ink.
  const Color sun{reduced ? white : Color(255, 204, 102)}, cloud{reduced ? purple : Color(190, 190, 205)};
  const Color water{ringed ? signal_color : reduced ? white : Color(120, 160, 255)}, bolt{reduced ? white : Color(255, 230, 60)};

  static std::string degrees(const Temperature &temperature) {
    if (!temperature.valid) return "--°";
    return (temperature.degrees < 0 ? "−" : "") + std::to_string(std::abs(temperature.degrees)) + "°";
  }
  static const char *name(Condition condition) {
    static constexpr const char *names[] = {
      "KLARE NACHT", "BEWÖLKT", "UNWETTER", "NEBEL", "HAGEL", "GEWITTER", "GEWITTER, REGEN", "TEILS BEWÖLKT",
      "STARKREGEN", "REGEN", "SCHNEE", "SCHNEEREGEN", "SONNIG", "WINDIG", "WINDIG, WOLKEN", "UNBEKANNT"};
    return names[static_cast<int>(condition)];
  }
  // Within a ring, which is a dial with twelve hours for the rain.
  void ring_now() {
    ring_ground();
    for (int i = 0; i < 12 && s_.time_valid; ++i)
      if (rain_at((s_.hour + i) % 24) >= 0.05f) akudiko_ring::value(it_, (s_.hour + i) % 12 * 30 + 3, 24, signal_color);
    const std::string warmth = degrees(w_.temperature);
    Font *font = width(font_.digits, warmth) <= 84 ? font_.digits : font_.big;
    icon(w_.condition, 82, 71, 25);
    two_parts(font == font_.digits ? 91 : 86, font, warmth, "", 0, 119, false);
    centred(119, font_.value, color_->value, name(w_.condition));
    for (size_t i = 0; i < w_.hours.size(); ++i) {
      const auto &hour = w_.hours[i];
      const int x = size / 2 + (int(i) - 2) * 30;
      const float rain = rain_at(hour.hour);
      const int height = rain >= 0.05f ? 7 + int(std::min(3.0f, rain) * 4) : 7;
      text(x, 139, font_.label, color_->detail, TextAlign::BASELINE_CENTER, format("%02d", hour.hour));
      akudiko_smooth::box(it_, x - 3, 162 - height, 7, height, 3, rain >= 0.05f ? water : color_->bar_off, ground);
      text(x, 179, font_.label, color_->value, TextAlign::BASELINE_CENTER, degrees(hour.temperature));
    }
    centred(201, font_.label, color_->detail, "Morgen " + degrees(w_.high) + " / " + degrees(w_.low));
  }
  // With two angles: now and the next hours, one row each.
  void rows() {
    row_of(0, s_.time_valid ? s_.hour : -1, w_.condition, w_.temperature);
    for (size_t i = 0; i < w_.hours.size() && i < 3; ++i)
      row_of(int(i) + 1, w_.hours[i].hour, w_.hours[i].condition, w_.hours[i].temperature);
  }
  void row_of(int index, int hour, Condition condition, const Temperature &temperature) {
    constexpr int blocks = 7;
    const int y = 76 + index * 28;
    const bool now = index == 0;
    const Color back = now ? shades.marked : ground, color = now ? white : color_->value;
    if (now) akudiko_smooth::box(it_, 58, y, 168, 26, 3, back, ground);
    text(84, y + 21, font_.value, color, TextAlign::BASELINE_RIGHT, hour < 0 ? "--" : format("%02d", hour), back);
    icon(condition, 104, y + 11, 9);
    text(150, y + 21, font_.value, color, TextAlign::BASELINE_RIGHT, degrees(temperature), back);
    const float rain = rain_at(hour);
    if (!std::isfinite(rain)) return;
    // Half a millimetre for each block.
    const int lit = rain < 0.05f ? 0 : std::min(blocks, 1 + int(rain / 0.5f));
    for (int i = 0; i < blocks; ++i)
      it_.filled_rectangle(160 + i * 9, y + 8, 7, 10, i < lit ? water : now ? shades.marked_off : color_->bar_off);
  }
  // Rain in millimetres during this hour if the source supplies it.
  virtual float rain_at(int) const { return NAN; }

  void hours() {
    constexpr int column = 30;
    for (size_t i = 0; i < w_.hours.size(); ++i) {
      const auto &hour = w_.hours[i];
      const int x = 74 + int(i) * column;
      text(x, 126, font_.label, color_->detail, TextAlign::BASELINE_CENTER, format("%02d", hour.hour));
      icon(hour.condition, x, 138, 8);
      text(x, 163, font_.label, color_->value, TextAlign::BASELINE_CENTER, degrees(hour.temperature));
    }
  }

  // ---- Weather symbols; r is half of the height ---------------------------------
  void icon(Condition condition, int x, int y, int r) {
    const int top = y - r / 3;           // cloud with something below it
    switch (condition) {
      case Condition::sunny: return draw_sun(x, y, r);
      case Condition::clear_night: return draw_moon(x, y, r);
      case Condition::cloudy: return draw_cloud(x, y, r);
      case Condition::partly_cloudy:
        draw_sun(x + r / 2, y - r / 3, r * 2 / 3);
        return draw_cloud(x - r / 4, y + r / 4, r * 4 / 5);
      case Condition::fog: return lines(x, y, r, cloud);
      case Condition::windy: return lines(x, y, r, water);
      case Condition::windy_variant:
        draw_cloud(x, top, r * 4 / 5);
        return lines(x, y + r * 3 / 4, r / 2, water);
      case Condition::rainy: draw_cloud(x, top, r); return drops(x, y, r, 2);
      case Condition::pouring: draw_cloud(x, top, r); return drops(x, y, r, 3);
      case Condition::snowy: draw_cloud(x, top, r); return flakes(x, y, r, 3, white);
      case Condition::hail: draw_cloud(x, top, r); return flakes(x, y, r, 3, water);
      case Condition::snowy_rainy: draw_cloud(x, top, r); drops(x - r / 3, y, r, 1); return flakes(x + r / 3, y, r, 1, white);
      case Condition::lightning: draw_cloud(x, top, r); return flash(x, y, r);
      case Condition::lightning_rainy: draw_cloud(x, top, r); flash(x - r / 3, y, r); return drops(x + r / 2, y, r, 1);
      case Condition::exceptional:
        it_.filled_rectangle(x - 1, y - r, 3, r * 5 / 4, offline);
        return it_.filled_rectangle(x - 1, y + r - 3, 3, 3, offline);
      default: return text(x, y + 5, font_.label, color_->detail, TextAlign::BASELINE_CENTER, "?");
    }
  }
  void draw_sun(int x, int y, int r) {
    it_.filled_circle(x, y, r / 2, sun);
    for (int angle = 0; angle < 360; angle += 45) {
      const float c = std::cos(angle * 0.0174533f), s = std::sin(angle * 0.0174533f);
      const float inner = r / 2 + 2;
      it_.line(x + int(std::lround(inner * c)), y + int(std::lround(inner * s)), x + int(std::lround(r * c)),
               y + int(std::lround(r * s)), sun);
    }
  }
  void draw_moon(int x, int y, int r) {
    it_.filled_circle(x, y, r * 4 / 5, sun);
    it_.filled_circle(x + r / 2, y - r / 3, r * 2 / 3, ground);
  }
  void draw_cloud(int x, int y, int r) {
    const int small = std::max(2, r * 2 / 5), large = std::max(3, r * 3 / 5);
    it_.filled_circle(x - r / 2, y + r / 5, small, cloud);
    it_.filled_circle(x + r * 3 / 5, y + r / 5, small, cloud);
    it_.filled_circle(x, y - r / 6, large, cloud);
    it_.filled_rectangle(x - r / 2, y + r / 5, r / 2 + r * 3 / 5, small + 1, cloud);
  }
  void drops(int x, int y, int r, int count) {
    const int length = std::max(3, r / 2), space = std::max(4, r / 2);
    for (int i = 0; i < count; ++i) {
      const int from = x - (count - 1) * space / 2 + i * space;
      it_.line(from + 1, y + r - length, from - 1, y + r, water);
      it_.line(from + 2, y + r - length, from, y + r, water);
    }
  }
  void flakes(int x, int y, int r, int count, Color color) {
    const int space = std::max(4, r / 2), dot = r > 10 ? 3 : 2;
    for (int i = 0; i < count; ++i)
      it_.filled_rectangle(x - (count - 1) * space / 2 + i * space - 1, y + r - 2 - (i % 2 ? 0 : 2), dot, dot, color);
  }
  void flash(int x, int y, int r) {
    const int half = std::max(2, r / 4);
    it_.filled_triangle(x + half, y + r / 4, x - half, y + r * 2 / 3, x + 1, y + r * 2 / 3, bolt);
    it_.filled_triangle(x - 1, y + r / 2, x + half, y + r / 2, x - half, y + r, bolt);
  }
  void lines(int x, int y, int r, Color color) {
    const int step = std::max(3, r / 2);
    for (int i = -1; i <= 1; ++i)
      it_.filled_rectangle(x - r + (i ? r / 3 : 0), y + i * step - 1, 2 * r - (i ? r / 3 : 0), 2, color);
  }

  const akudiko_weather::Weather &w_;
};
}  // namespace akudiko_screens
