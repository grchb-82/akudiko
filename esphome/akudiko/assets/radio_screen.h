#pragma once
#include <vector>
#include "radio.h"
#include "radio_sound.h"
#include "screens.h"

// Page "Radio". Only drawing.
namespace akudiko_screens {
class RadioScreen : public Screen {
 public:
  using Screen::Screen;
  // Place of the levels, which are drawn more often than the rest
  static constexpr int levels_x = left, levels_y = 110, levels_width = 150, levels_height = 36;

  void draw(const akudiko_radio::Station &station, const akudiko_radio::Session &session, float volume,
            const akudiko_radio::Remote &remote) {
    const bool found = station.count > 0, on = remote.used() ? remote.on() : session.on();
    const std::string place = found ? format("%d/%d", station.place, station.count) : "";
    frame(standard_palette, "RADIO", clock(), found ? "WEITER" : "", "LAUTER");
    segment_labels("LEISER", on ? "STOPP" : found ? "START" : "");
    if (twin_angles) twin_heading("RADIO", place);
    else heading(station.filter, place);
    name(station.name.empty() ? "KEINE SENDER" : reduced ? station.name : upper(station.name), on);
    levels(session.playing());
    if (found) dial(station);
    if (remote.failed() && s_.online) return row(upper(remote.name), "FEHLER");
    if (remote.used() && s_.online)
      return row(upper(remote.name), !remote.on() ? "GESTOPPT" : remote.state == 1 ? "VERBINDE" : format("%d %%", remote.volume));
    row(!s_.online ? "OFFLINE" : !session.on() ? "GESTOPPT" : !session.playing() ? "VERBINDE" :
            format("LÄUFT %d MIN", session.minutes(s_.now_ms)),
        format("%.0f %%", volume * 100));
  }

  // Bands of the sound that is heard now, a flat line when nothing plays.
  void levels(bool playing) {
    using akudiko_radio::spectrum;
    constexpr int step = 10, rows = 6, bottom = 141;
    for (int i = 0; i < spectrum.bands; ++i) {
      const int lit = playing ? 1 + int(spectrum.level[i] * (rows - 1) + 0.5f) : 0;
      for (int k = 0; k < rows; ++k) {
        const int x = left + i * step, y = bottom - k * 6;
        // Without a frame only the lit dots are shown, the highest one in the signal colour.
        if (reduced && k >= std::max(1, lit)) break;
        const Color color = k >= lit ? color_->bar_off : reduced ? k == lit - 1 ? signal_color : color_->value
                            : k >= 4 ? color_->primary : k >= 2 ? color_->secondary : color_->accent;
        if (ringed) disc(x + 3, y + 2, 2.4f, color);
        else it_.filled_rectangle(x, y, 7, 4, color);
      }
    }
  }

 private:
  void name(const std::string &value, bool on) {
    const int available = right - left;
    Font *font = width(font_.title, value) <= available ? font_.title
                 : width(font_.value, value) <= available ? font_.value : font_.label;
    text(left, 100, font, on && !reduced ? white : color_->value, TextAlign::BASELINE_LEFT, shorten(font, value, available));
  }
  // All stations like on the dial of an old radio, with a larger dot at the present one.
  void dial(const akudiko_radio::Station &station) {
    constexpr int margin = 6, y = 157, most = 24;   // more dots than that would touch each other
    const int wide = right - left;
    const auto at = [&](int place) {
      return left + margin + (station.count > 1 ? (place - 1) * (wide - 2 * margin) / (station.count - 1) : 0);
    };
    it_.filled_rectangle(left, y, wide, 2, color_->bar_off);
    if (station.count <= most)
      for (int place = 1; place <= station.count; ++place) akudiko_smooth::disc(it_, at(place), y + 1, 3, color_->detail, ground);
    if (station.place)
      akudiko_smooth::disc(it_, at(station.place), y + 1, 5.5f, reduced ? signal_color : color_->primary, ground);
  }
};

// Small piece of the display that is drawn in memory and sent alone, which takes a tenth of the time.
class Strip : public Display {
 public:
  Strip(int x, int y, int width, int height)
      : x_(x), y_(y), width_(width), height_(height), pixels_(width * height) {}
  void clear() override { this->fill(ground); }
  void fill(Color color) override { std::fill(pixels_.begin(), pixels_.end(), stored(color)); }
  void draw_pixel_at(int x, int y, Color color) override {
    if (x >= x_ && y >= y_ && x < x_ + width_ && y < y_ + height_) pixels_[(y - y_) * width_ + x - x_] = stored(color);
  }
  void send(Display &screen) {
    screen.draw_pixels_at(x_, y_, width_, height_, reinterpret_cast<const uint8_t *>(pixels_.data()),
                          esphome::display::COLOR_BITNESS_565, true);
  }
  void update() override {}
  esphome::display::DisplayType get_display_type() override { return esphome::display::DISPLAY_TYPE_COLOR; }

 protected:
  static uint16_t stored(Color color) {
    const uint16_t value = (color.r & 0xF8) << 8 | (color.g & 0xFC) << 3 | color.b >> 3;
    return uint16_t(value << 8 | value >> 8);
  }
  int get_width_internal() override { return size; }
  int get_height_internal() override { return size; }
  int x_, y_, width_, height_;
  std::vector<uint16_t> pixels_;
};
}  // namespace akudiko_screens
