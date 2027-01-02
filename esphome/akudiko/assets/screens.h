#pragma once
#include <cmath>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <algorithm>
#include <string>
#include <vector>
#include "esphome/components/font/font.h"
#include "alarm_schedule.h"
#include "alarm_editor.h"
#include "battery.h"
#include "skin.h"
#include "spelling.h"
#include "twin_angles.h"

// Contents of all views. The firmware fills State from its entities; this file
// only draws and never reads or changes device state.
namespace akudiko_screens {
using namespace akudiko_lcars;
using esphome::font::Font;
using esphome::display::TextAlign;

struct Fonts {
  Font *label, *value, *title, *big;
  Font *digits{nullptr};           // large numbers within a ring
};

struct State {
  uint32_t now_ms{0};
  int page{-1};
  bool online{false}, wifi{false}, assist{false};
  bool time_valid{false};
  int hour{0}, minute{0}, second{0}, weekday{0}, day{0}, month{0};  // weekday: Monday = 0
  std::string profile;
  std::string status;              // short text in the lower right segment
  int charge{-1};                  // percent, -1 while the device is supplied by USB

  int next_alarm{-1};              // minute of the day, -1 = none
  int next_slot{0}, alarm_index{0}, alarm_count{0};  // shown one of the active alarms
  int slot{0}, alarm_minute{0}, alarm_days{0};
  akudiko_alarm::Field alarm_field{akudiko_alarm::Field::none};  // being changed by swiping
  bool alarm_enabled{false}, alarm_beacon{false};

  bool climate_ready{false}, climate_adjustable{false}, climate_busy{false};
  bool climate_switchable{false}, climate_on{false};
  std::string climate_preset;      // empty if the thermostat offers none
  std::string climate_notice;      // why the last change was refused
  float actual{NAN}, target{NAN};

  const char *mic_status{""};
  bool mic_active{false}, mic_result{false}, mic_auto{false};
  float mic_peak{0}, mic_rms{0}, mic_clip{0};
  int mic_gain{0};

  bool scan_enabled{false}, scan_active{false};
  std::string anchor_summary;      // status|beacon|distance|count, see integration
  float rssi{NAN};
  uint32_t rssi_age_ms{0};

  int voice_phase{0};              // 1 listening, 2 processing, 3 answer, 5 microphone not open yet
  akudiko_feedback::Failure failure{akudiko_feedback::Failure::refused};
  std::string refusal;             // reason, empty if none is known
  std::string authorization;
};

inline std::string format(const char *pattern, ...) {
  char buffer[48];
  va_list arguments;
  va_start(arguments, pattern);
  std::vsnprintf(buffer, sizeof(buffer), pattern, arguments);
  va_end(arguments);
  return buffer;
}

// Upper case for ASCII and the German umlauts (UTF-8, second byte after 0xC3).
// Views without a frame keep the spelling, see spelling.h.
inline std::string upper(std::string text) {
  if (reduced) return text;
  for (size_t i = 0; i < text.size(); ++i) {
    const auto c = static_cast<uint8_t>(text[i]);
    const bool umlaut = i > 0 && static_cast<uint8_t>(text[i - 1]) == 0xC3 && c >= 0xA0 && c <= 0xBE && c != 0xB7;
    if ((c >= 'a' && c <= 'z') || umlaut) text[i] = static_cast<char>(c - 0x20);
  }
  return text;
}

// One decimal place with a German decimal comma.
inline std::string decimal(float value) {
  std::string text = format("%.1f", value);
  const size_t point = text.find('.');
  if (point != std::string::npos) text[point] = ',';
  return text;
}

inline std::string field(const std::string &text, int index) {
  size_t begin = 0;
  for (; index > 0; --index) {
    begin = text.find('|', begin);
    if (begin == std::string::npos) return {};
    ++begin;
  }
  return text.substr(begin, text.find('|', begin) - begin);
}

inline const char *weekday_name(int weekday) {
  static constexpr const char *names[] = {"MO", "DI", "MI", "DO", "FR", "SA", "SO"};
  return weekday >= 0 && weekday < 7 ? names[weekday] : "--";
}
inline const char *long_weekday(int weekday) {
  static constexpr const char *names[] = {"MONTAG", "DIENSTAG", "MITTWOCH", "DONNERSTAG", "FREITAG", "SAMSTAG", "SONNTAG"};
  return weekday >= 0 && weekday < 7 ? names[weekday] : "--";
}

class Screen {
 public:
  Screen(Display &it, const Fonts &fonts, const State &state) : it_(it), font_(fonts), s_(state) {}

  void draw(View view) {
    switch (view) {
      case View::climate: return climate();
      case View::microphone: return microphone();
      case View::clock_alarm: return alarm_settings();
      case View::anchor: return anchor();
      case View::voice: return voice();
      case View::authorization: return authorization();
      case View::red_alert: return house_alert(red_palette, "ROT");
      case View::yellow_alert: return house_alert(yellow_palette, "GELB");
      case View::wake_alarm: return wake_alarm();
      case View::denied: return denied();
      case View::confirmed: return confirmed();
      case View::connection: return connection();
      default: return home();
    }
  }

 protected:
  static constexpr int left = 60, right = 206;

  // The background colour is needed to smooth the glyph edges.
  void text(int x, int y, Font *font, Color color, TextAlign align, const std::string &value,
            Color background = ground) {
    it_.print(x, y, font, color, align, spelled(value).c_str(), background);
  }
  static std::string spelled(const std::string &value) { return reduced ? akudiko_spelling::normal(value) : value; }
  int width(Font *font, const std::string &value) {
    int x, y, w, h;
    it_.get_text_bounds(0, 0, spelled(value).c_str(), font, TextAlign::TOP_LEFT, &x, &y, &w, &h);
    return w;
  }
  std::string cut(Font *font, std::string value, int available) {
    value = spelled(value);
    while (value.size() > 1 && width(font, value) > available) {
      // Never leave half of a two-byte umlaut behind.
      while ((static_cast<uint8_t>(value.back()) & 0xC0) == 0x80) value.pop_back();
      value.pop_back();
    }
    return value;
  }
  std::string clock() const { return s_.time_valid ? format("%02d:%02d", s_.hour, s_.minute) : "--:--"; }

  void frame(const Palette &color, const std::string &title, const std::string &corner,
             const std::string &action, const char *side = nullptr, bool side_active = true) {
    color_ = &color;
    // The left segment names the missing connection unless a page uses it.
    const bool connection = side == nullptr;
    if (connection) {
      side = s_.wifi && !s_.online ? "HA" : "WLAN";
      side_active = s_.online;
    }
    if (reduced) return plain_frame(title, corner, action, side, side_active, connection, &color == &red_palette, &color == &green_palette);
    const Color side_color = side_active ? color.accent : connection ? offline : inactive;
    if (twin_angles) return twin_frame(title, corner, action, side, side_color);
    draw_angle(it_, color, side_color);
    text(154, 42, font_.label, ground, TextAlign::BASELINE_RIGHT, title, color.primary);
    text(166, 42, font_.label, ground, TextAlign::BASELINE_LEFT, corner, color.secondary);
    text(42, 115, font_.label, ground, TextAlign::BASELINE_RIGHT, side, side_color);
    text(130, 214, font_.label, ground, TextAlign::BASELINE_LEFT, action, color.primary);
  }
  // Labels of the two lower segments on the left when they are buttons.
  void segment_labels(const char *highlight, const char *footer) {
    if (reduced) {
      side_key(148, highlight, color_->value);
      return bottom_key(54, footer);
    }
    if (twin_angles) {
      text(42, 153, font_.label, ground, TextAlign::BASELINE_RIGHT, highlight, color_->highlight);
      return twin_key(akudiko_twin::first_key, footer, color_->secondary);
    }
    text(42, 149, font_.label, ground, TextAlign::BASELINE_RIGHT, highlight, color_->highlight);
    text(112, 214, font_.label, ground, TextAlign::BASELINE_RIGHT, footer, color_->secondary);
  }
  void heading(const std::string &value, const std::string &note = "") {
    if (twin_angles) return twin_heading(value, note);
    // Without a frame there is more space on the right.
    const int end = reduced ? 216 : right;
    const int available = end - left - (note.empty() ? 0 : width(font_.label, note) + 6);
    const Color color = !reduced ? color_->label : marked_ ? mark_ : color_->value;
    text(left, 70, font_.label, color, TextAlign::BASELINE_LEFT, cut(font_.label, value, available));
    if (!note.empty()) text(end, 70, font_.label, color_->detail, TextAlign::BASELINE_RIGHT, note);
  }
  void big(const std::string &value, const std::string &unit = "") {
    text(left, 123, font_.big, color_->value, TextAlign::BASELINE_LEFT, value);
    if (!unit.empty())
      text(left + width(font_.big, value) + 8, 123, font_.value, color_->unit, TextAlign::BASELINE_LEFT, unit);
  }
  // Where the header has to keep the name of the page.
  void subheading(const std::string &title, const std::string &value, const std::string &note = "") {
    if (twin_angles) twin_heading(title, value);
    else heading(value, note);
  }
  // Words instead of a number; long texts use the smaller font.
  void words(const std::string &value) {
    Font *font = width(font_.title, value) <= 162 ? font_.title : font_.value;
    if (ringed) font = width(font_.title, value) <= 158 ? font_.title : width(font_.value, value) <= 158 ? font_.value : font_.label;
    text(left, 114, font, color_->value, TextAlign::BASELINE_LEFT, reduced ? cut(font, value, 158) : value);
  }
  void row(const std::string &first, const std::string &second = "") {
    // A long first text switches to the small font and is cut at the second text.
    Font *small = reduced ? font_.label : font_.value;
    const int available = right - left - (second.empty() ? 0 : width(small, second) + 8);
    Font *font = width(font_.value, first) <= available ? font_.value : font_.label;
    text(left, 184, font, color_->value, TextAlign::BASELINE_LEFT, cut(font, first, available));
    text(right, 184, small, color_->detail, TextAlign::BASELINE_RIGHT, second);
  }
  // ---- Two angles --------------------------------------------------------------------
  void twin_frame(const std::string &title, const std::string &corner, const std::string &action, const char *side,
                  Color side_color) {
    akudiko_twin::draw_frame(it_, *color_, side_color);
    text(42, 115, font_.label, ground, TextAlign::BASELINE_RIGHT, side, side_color);
    corner_ = corner;
    twin_heading(title, "");
    // What only informs is no button and gets no field.
    if (informs(action)) text(126, 211, font_.label, color_->detail, TextAlign::BASELINE_LEFT, action);
    else twin_key(akudiko_twin::second_key, action, color_->primary);
  }
  void twin_key(const Box &box, const std::string &label, Color color) {
    if (label.empty()) return;
    akudiko_smooth::box(it_, box.x, box.y, box.width, box.height, 11, color, ground);
    text(box.x + box.width / 2, box.y + 16, font_.label, ground, TextAlign::BASELINE_CENTER, cut(font_.label, label, box.width - 6), color);
  }
  // The header takes the heading; a note replaces the time or date.
  void twin_heading(const std::string &value, const std::string &note) {
    using namespace akudiko_twin;
    header.draw(it_, ground);
    std::string corner = note.empty() ? corner_ : note;
    const auto available = [&] { return header_right - header_left - (corner.empty() ? 0 : width(font_.label, corner) + 5); };
    // A long heading is more important than the time.
    if (note.empty() && width(font_.label, value) > available()) corner.clear();
    Font *font = width(font_.value, value) <= available() ? font_.value : font_.label;
    text(header_left, header_line, font, color_->label, TextAlign::BASELINE_LEFT, shorten(font, value, available()));
    text(header_right, header_line, font_.label, color_->detail, TextAlign::BASELINE_RIGHT, corner);
  }
  // One entry: title and a small line below it. What applies now has a field behind it.
  enum class Mark { none, now, past, late };
  void twin_row(int y, Mark mark, const std::string &title, const std::string &detail, const std::string &end = "") {
    constexpr int height = 37, dot = 56, begin = 68, field = 63;
    const bool now = mark == Mark::now, past = mark == Mark::past, late = mark == Mark::late;
    const Color back = now ? shades.marked : ground;
    if (now) akudiko_smooth::box(it_, field, y, 230 - field, height, 3, back, ground);
    akudiko_smooth::disc(it_, dot, y + 11, 3, past ? shades.past : late ? offline : color_->label, ground);
    const int available = 226 - begin - (end.empty() ? 0 : width(font_.value, end) + 8);
    Font *font = width(font_.value, title) <= available ? font_.value : font_.label;
    const Color main = past ? shades.past : now ? white : color_->value;
    text(begin, y + 17, font, main, TextAlign::BASELINE_LEFT, shorten(font, title, available), back);
    text(begin, y + 33, font_.label, past ? shades.past : late ? offline : now ? color_->bar : color_->detail,
         TextAlign::BASELINE_LEFT, shorten(font_.label, detail, 226 - begin), back);
    if (!end.empty()) text(224, y + 17, font_.value, main, TextAlign::BASELINE_RIGHT, end, back);
  }
  // A shortened text ends with a dot.
  std::string shorten(Font *font, const std::string &value, int available) {
    if (width(font, value) <= available) return value;
    std::string part = cut(font, value, available - width(font, "."));
    while (!part.empty() && part.back() == ' ') part.pop_back();
    return part + ".";
  }

  // ---- Without a frame -------------------------------------------------------------
  // The buttons have the same places as the segments of the frame. A disc marks a button;
  // a label without a disc only informs.
  static bool informs(const std::string &label) {
    for (const char *state : {"", "-", "--", "BEREIT", "WARTEN", "OFFLINE", "PAUSE", "WECKER", "ALARM", "HA", "NINA", "SYSTEM",
                              "LERNEN", "FEHLER", "SCAN"})
      if (label == state) return true;
    return label.find_first_of("0123456789:%") != std::string::npos || label.find("°") != std::string::npos;
  }
  void disc(float x, float y, float radius, Color color) { akudiko_smooth::disc(it_, x, y, radius, color, ground); }
  void bottom_key(int x, const std::string &label, bool button = true) {
    if (label.empty()) return;
    if (button) disc(x, 205, 7, color_->value);
    text(button ? x + 11 : x, 210, font_.label, button ? color_->value : color_->detail, TextAlign::BASELINE_LEFT, label);
  }
  // Buttons at the left edge: the disc is above its label.
  void side_key(int y, const std::string &label, Color color) {
    if (label.empty()) return;
    const int x = ringed ? 36 : 32;
    if (!informs(label)) disc(x, y - 6, 5, color);
    text(x, informs(label) ? y + 5 : y + 14, font_.label, color, TextAlign::BASELINE_CENTER, label);
  }
  void plain_frame(const std::string &title, const std::string &corner, const std::string &action, const char *side,
                   bool side_active, bool connection, bool fault, bool success) {
    color_ = &standard_palette;
    marked_ = fault || success;
    mark_ = success ? Color(30, 160, 80) : signal_color;
    it_.fill(ground);
    text(left, 44, font_.label, color_->detail, TextAlign::BASELINE_LEFT, title);
    text(ringed ? 192 : 198, 44, font_.label, color_->detail, TextAlign::BASELINE_RIGHT, corner);
    if (!connection) side_key(104, side, side_active ? color_->value : color_->detail);
    else if (!side_active) text(32, 109, font_.label, signal_color, TextAlign::BASELINE_CENTER, side);
    bottom_key(ringed ? 128 : 131, action, !informs(action));
    if (ringed) akudiko_ring::narrow_ring(it_, s_.page < 0 ? -1 : order_index(s_.page), signal_color);
  }

  // ---- Within a ring -----------------------------------------------------------------
  // Main views: the contents are centred, and the ring around them shows a value, see ring.h.
  void ring_ground(bool track = true) {
    color_ = &standard_palette;
    akudiko_ring::backdrop(it_, track);
  }
  void centred(int y, Font *font, Color color, const std::string &value, int available = 176) {
    text(size / 2, y, font, color, TextAlign::BASELINE_CENTER, width(font, value) <= available ? value : shorten(font, value, available));
  }
  // Numbers in two colours, a little closer together than the typeface has it.
  void two_parts(int y, Font *font, const std::string &first, const std::string &second, int space, int x = size / 2,
                 bool in_the_middle = true) {
    constexpr int closer = 2;
    // Night mode has only one hue.
    const Color second_color = akudiko_skin::is_night ? color_->detail : signal_color;
    const auto length = [&](const std::string &part) {
      int sum = 0;
      for (const auto &letter : letters(part)) sum += width(font, letter) - closer;
      return sum;
    };
    if (in_the_middle) x -= (length(first) + (second.empty() ? 0 : space + length(second)) - closer) / 2;
    for (const bool later : {false, true}) {
      for (const auto &letter : letters(later ? second : first)) {
        it_.print(x, y, font, later ? second_color : color_->value, TextAlign::BASELINE_LEFT, letter.c_str(), ground);
        x += width(font, letter) - closer;
      }
      x += space;
    }
  }
  static std::vector<std::string> letters(const std::string &value) {
    std::vector<std::string> list;
    for (const char c : value) {
      if ((static_cast<uint8_t>(c) & 0xC0) == 0x80 && !list.empty()) list.back() += c;
      else list.emplace_back(1, c);
    }
    return list;
  }
  // One of three entries: a time or a number, a title and a note.
  void ring_row(int index, const std::string &first, const std::string &title, const std::string &note, bool marked) {
    const int y = 66 + index * 39;
    text(82, y + 17, font_.value, marked ? signal_color : color_->value, TextAlign::BASELINE_RIGHT, first);
    text(91, y + 14, font_.label, color_->value, TextAlign::BASELINE_LEFT, shorten(font_.label, title, 116));
    text(91, y + 29, font_.label, color_->detail, TextAlign::BASELINE_LEFT, shorten(font_.label, note, 112));
  }
  // A dot for each page of the view; a tap on them turns it.
  void ring_pages(int shown, int count) {
    if (count < 2) return;
    count = std::min(count, 7);
    for (int i = 0; i < count; ++i) {
      const float x = size / 2 + (i - (count - 1) / 2.0f) * 14;
      if (i == shown) disc(x, 199, 4.5f, signal_color);
      else akudiko_smooth::ring(it_, x, 199, 3.7f, 1.6f, signal_color, ground);
    }
  }

  void button_shape(const Box &box, Color color) {
    if (reduced) return akudiko_smooth::box(it_, box.x, box.y, box.width, box.height, 14, color, ground);
    constexpr int radius = 7;
    it_.filled_rectangle(box.x + radius, box.y, box.width - 2 * radius, box.height, color);
    it_.filled_rectangle(box.x, box.y + radius, box.width, box.height - 2 * radius, color);
    for (const int x : {box.x + radius, box.x + box.width - radius - 1})
      for (const int y : {box.y + radius, box.y + box.height - radius - 1})
        it_.filled_circle(x, y, radius, color);
  }
  // Pale buttons of the views without a frame have a dark label.
  Color label_on(Color field) const { return reduced && field == inactive ? color_->value : ground; }
  void button(const Box &box, Color color, const std::string &value) {
    button_shape(box, color);
    text(box.x + box.width / 2, box.y + (box.height + font_.value->get_capheight()) / 2, font_.value, label_on(color),
         TextAlign::BASELINE_CENTER, value, color);
  }
  // Large minus or plus sign, independent of the typeface.
  void sign_button(const Box &box, Color color, bool plus) {
    constexpr int length = 18, thickness = 4;
    const int x = box.x + box.width / 2, y = box.y + box.height / 2;
    if (reduced) disc(x, y, 15, color);
    else button_shape(box, color);
    it_.filled_rectangle(x - length / 2, y - thickness / 2, length, thickness, label_on(color));
    if (plus) it_.filled_rectangle(x - thickness / 2, y - length / 2, thickness, length, label_on(color));
  }

  // ---- Charge of the cell ------------------------------------------------------------
  bool on_battery() const { return s_.charge >= 0; }
  bool low_charge() const { return s_.charge <= akudiko_battery::low_percent; }
  std::string charge() const { return format("%d%%", s_.charge); }
  // Four cells and the percentage; x is the right edge.
  void gauge(int x, int baseline, Color lit, Color unlit, Color back) {
    constexpr int cell = 6, space = 2, height = 12;
    text(x, baseline, font_.label, lit, TextAlign::BASELINE_RIGHT, charge(), back);
    const int start = x - width(font_.label, charge()) - 5 - akudiko_battery::quarters * (cell + space) + space;
    for (int i = 0; i < akudiko_battery::quarters; ++i)
      it_.filled_rectangle(start + i * (cell + space), baseline - height, cell, height,
                           i < akudiko_battery::lit_quarters(s_.charge) ? lit : unlit);
  }
  // Own segment of the frame, only while the cell supplies the device.
  void charge_segment(const Box &box, Color usual, int x, int baseline) {
    if (!on_battery()) return;
    const Color color = low_charge() ? offline : usual;
    Box{box.x, box.y - gap, box.width, box.height + gap}.draw(it_, ground);
    box.draw(it_, color);
    gauge(x, baseline, ground, akudiko_smooth::mix(ground, color, 0.28f), color);
  }

  void home() {
    frame(standard_palette, "AKUDIKO", s_.time_valid ? format("%02d.%02d.", s_.day, s_.month) : "--.--.", s_.status);
    heading(upper(s_.profile));
    big(clock());
    draw_bar(it_, *color_, s_.time_valid ? s_.second / 6 + 1 : 0);
    charge_segment({0, 199, 118, 41}, color_->accent, 112, 214);
    row(s_.time_valid ? weekday_name(s_.weekday) : "--",
        s_.next_alarm < 0 ? "KEIN WECKER"
                          : format("WECKER %d %02d:%02d", s_.next_slot + 1, s_.next_alarm / 60, s_.next_alarm % 60));
    // Tapping the segment below shows the other active alarms.
    if (s_.alarm_count > 1)
      segment_labels(format("%d/%d", s_.alarm_index + 1, s_.alarm_count).c_str(), "");
  }

  void climate() {
    if (twin_angles) return twin_climate();
    const Palette &color = standard_palette;
    draw_double_angle(it_, color);
    text(62, 37, font_.label, color.accent, TextAlign::BASELINE_LEFT, "RAUMKLIMA");
    const std::string value = s_.climate_ready && std::isfinite(s_.actual) ? decimal(s_.actual) : "--,-";
    text(62, 89, font_.big, color.value, TextAlign::BASELINE_LEFT, value);
    text(62 + width(font_.big, value) + 8, 89, font_.value, color.unit, TextAlign::BASELINE_LEFT, "°C");

    const bool target = s_.climate_ready && std::isfinite(s_.target);
    text(68, 158, font_.label, color.label, TextAlign::BASELINE_LEFT, "SOLL");
    text(199, 158, font_.value, color.label, TextAlign::BASELINE_RIGHT, target ? decimal(s_.target) + " °C" : "--,- °C");
    if (!s_.climate_preset.empty()) {
      const std::string preset = cut(font_.label, upper(s_.climate_preset), 60);
      text(188, 37, font_.label, color.highlight, TextAlign::BASELINE_RIGHT, preset);
      text(44, 152, font_.label, ground, TextAlign::BASELINE_RIGHT, "MODUS", color.secondary);
    }
    if (!s_.climate_notice.empty()) {
      Font *font = width(font_.value, s_.climate_notice) <= 138 ? font_.value : font_.label;
      text(68, 190, font, offline, TextAlign::BASELINE_LEFT, s_.climate_notice);
    } else if (target && s_.climate_adjustable && !s_.climate_busy) {
      sign_button(climate_minus, color.accent, false);
      sign_button(climate_plus, color.primary, true);
    } else {
      text(68, 190, font_.value, color.value, TextAlign::BASELINE_LEFT, climate_status(target));
    }
    if (s_.climate_switchable) {
      const Color power = s_.climate_on ? color.highlight : inactive;
      double_angle::bottom.draw(it_, power);
      text(46, 191, font_.label, ground, TextAlign::BASELINE_RIGHT, s_.climate_on ? "AN" : "AUS", power);
    }
    text(130, 222, font_.label, color.accent, TextAlign::BASELINE_CENTER, clock());
  }

  const char *climate_status(bool target) const {
    return !s_.online ? "HA OFFLINE" : s_.climate_busy ? "ÜBERTRAGUNG" : s_.climate_switchable && !s_.climate_on ? "AUSGESCHALTET"
                      : !target ? "KEIN SOLLWERT" : "NUR ANZEIGE";
  }
  void twin_climate() {
    const bool preset = !s_.climate_preset.empty();
    frame(standard_palette, "RAUMKLIMA", clock(), "", preset ? "MODUS" : "");
    segment_labels(s_.climate_switchable ? s_.climate_on ? "AN" : "AUS" : "", "");
    if (s_.climate_switchable && !s_.climate_on) {
      akudiko_twin::highlight.draw(it_, inactive);
      text(42, 153, font_.label, ground, TextAlign::BASELINE_RIGHT, "AUS", inactive);
    }
    const std::string value = s_.climate_ready && std::isfinite(s_.actual) ? decimal(s_.actual) : "--,-";
    text(56, 130, font_.big, color_->value, TextAlign::BASELINE_LEFT, value);
    text(56 + width(font_.big, value) + 8, 130, font_.value, color_->unit, TextAlign::BASELINE_LEFT, "°C");
    if (preset) text(218, 104, font_.label, color_->detail, TextAlign::BASELINE_RIGHT, cut(font_.label, upper(s_.climate_preset), 60));

    const bool target = s_.climate_ready && std::isfinite(s_.target), notice = !s_.climate_notice.empty();
    const bool adjustable = target && s_.climate_adjustable && !s_.climate_busy && !notice;
    const auto &fields = climate_fields();
    const Box field{54, 146, 170, 48};
    akudiko_smooth::box(it_, field.x, field.y, field.width, field.height, 6, shades.marked, ground);
    const int middle = field.x + field.width / 2;
    const auto line = [&](int y, Font *font, Color color, const std::string &value) {
      text(middle, y, font, color, TextAlign::BASELINE_CENTER, cut(font, value, field.width - 12), shades.marked);
    };
    line(165, font_.label, notice ? offline : color_->label, notice ? s_.climate_notice : adjustable ? "SOLL" : climate_status(target));
    line(187, font_.value, white, (adjustable ? "" : "SOLL ") + (target ? decimal(s_.target) + "°" : std::string("--,-°")));
    if (!adjustable) return;
    sign_button(fields.minus, color_->accent, false);
    sign_button(fields.plus, color_->primary, true);
  }

  void microphone() {
    frame(standard_palette, "MIKROFON", s_.mic_gain < 0 ? "-- DB" : format("%d DB", s_.mic_gain),
          s_.mic_active ? "STOPP" : "TEST", s_.mic_auto ? "AUTO" : "MAN.", s_.mic_auto);
    heading(upper(s_.mic_status));
    big(s_.mic_result ? format("%.0f", s_.mic_peak) : "--", "% PEAK");
    draw_bar(it_, *color_, s_.mic_result ? static_cast<int>(std::ceil(s_.mic_peak / 10.0f)) : 0);
    row(s_.mic_result ? "RMS " + decimal(s_.mic_rms) : "RMS --",
        s_.mic_result ? "CLIP " + decimal(s_.mic_clip) : "CLIP --");
  }

  // The part that is being changed by swiping is highlighted.
  void alarm_time() {
    using akudiko_alarm::Field;
    const std::string hours = format("%02d", s_.alarm_minute / 60), minutes = format("%02d", s_.alarm_minute % 60);
    if (s_.alarm_field == Field::none) return big(hours + ":" + minutes);
    const auto part = [&](int x, const std::string &value, bool changed) {
      text(x, 123, font_.big, changed ? color_->value : color_->label, TextAlign::BASELINE_LEFT, value);
    };
    part(left, hours, s_.alarm_field == Field::hours);
    part(left + width(font_.big, hours), ":", false);
    part(left + width(font_.big, hours + ":"), minutes, s_.alarm_field == Field::minutes);
  }
  void alarm_settings() {
    const int days = s_.alarm_days;
    frame(standard_palette, format("WECKER %d/3", s_.slot + 1), clock(), s_.alarm_enabled ? "AN" : "AUS",
          s_.alarm_beacon ? "BLE" : "HIER");
    if (!s_.alarm_enabled && twin_angles) {
      twin_key(akudiko_twin::second_key, "AUS", inactive);
    } else if (!s_.alarm_enabled && !reduced) {
      action_button.draw(it_, inactive);
      text(130, 214, font_.label, ground, TextAlign::BASELINE_LEFT, "AUS", inactive);
    }
    segment_labels("TAGE", "");
    subheading(format("WECKER %d", s_.slot + 1), days == 0 ? "EINMALIG" : days == 127 ? "TÄGLICH" : days == 31 ? "MO–FR"
                                                                        : days == 96 ? "SA–SO" : twin_angles ? "" : "WOCHENTAGE");
    alarm_time();
    // Seven weekday segments, Monday first.
    for (int day = 0; day < 7 && reduced; ++day) {
      const bool on = days & (1 << day);
      const char letter[] = {weekday_name(day)[0], 0};
      it_.print(left + day * 21 + 9, 144, font_.label, on ? color_->value : color_->detail, TextAlign::BASELINE_CENTER,
                letter, ground);
      if (on) disc(left + day * 21 + 9, 152, 2.5f, signal_color);
    }
    for (int day = 0; day < 7 && !reduced; ++day)
      it_.filled_rectangle(left + day * 21, 137, 18, 12, days & (1 << day) ? color_->bar : color_->bar_off);
    button(minus_button, color_->accent, "−5");
    button(plus_button, color_->primary, "+5");
  }

  void anchor() {
    frame(standard_palette, "ANKER", clock(), !s_.scan_enabled ? "AUS" : s_.scan_active ? "SCAN" : "BEREIT",
          "BLE", s_.scan_enabled);
    const std::string summary = s_.online ? s_.anchor_summary : "";
    const std::string distance = field(summary, 2), count = field(summary, 3);
    const bool measured = std::isfinite(s_.rssi);
    segment_labels(count.empty() ? "-" : count.c_str(), "");
    subheading("ANKER", !s_.online ? "HA OFFLINE" : summary.empty() ? "WARTE AUF HA" : upper(field(summary, 0)),
               measured ? format("%u S", static_cast<unsigned>(s_.rssi_age_ms / 1000)) : "");
    if (!measured) big("--", "DBM");
    else if (distance.empty()) big(format("%.0f", s_.rssi), "DBM");
    else big(distance, "M");
    // -100 dBm (no segment) to -40 dBm (all segments).
    draw_bar(it_, *color_, measured ? std::max(0, std::min(10, static_cast<int>((s_.rssi + 100.0f) / 6.0f))) : 0);
    const std::string beacon = upper(field(summary, 1));
    if (measured) row(beacon.empty() ? "BEACON" : beacon, format("%.0f DBM", s_.rssi));
    else row("KEIN EMPFANG");
  }

  void voice() {
    if (twin_angles) return twin_voice();
    frame(standard_palette, "ASSIST", clock(), "STOPP");
    heading("SPRACHASSISTENT");
    const int phase = s_.voice_phase;
    words(phase == 1 ? "ICH HÖRE ZU" : phase == 2 ? "VERARBEITUNG" : phase == 3 ? "ANTWORT" : "MOMENT");
    draw_bar(it_, *color_, phase == 1 ? 4 : phase == 2 ? 7 : phase == 3 ? 10 : 1);
    row("TIPPEN", "BEENDET");
  }

  void twin_voice() {
    const int phase = s_.voice_phase;
    const bool sound = phase == 1 || phase == 3;
    frame(standard_palette, "ASSIST", clock(), "STOPP");
    akudiko_smooth::box(it_, 54, 78, 172, 40, 4, shades.marked, ground);
    text(64, 109, font_.title, white, TextAlign::BASELINE_LEFT,
         phase == 1 ? "ICH HÖRE ZU" : phase == 2 ? "VERARBEITUNG" : phase == 3 ? "ANTWORT" : "MOMENT", shades.marked);
    // The wave moves while somebody speaks; it does not show the real level.
    static constexpr uint8_t wave[] = {4, 8, 14, 22, 30, 20, 34, 44, 36, 24, 40, 30, 18, 26, 14, 20, 10, 6, 8, 4};
    constexpr int count = sizeof(wave), step = 8;
    const int beat = s_.now_ms / 250 % count;
    for (int i = 0; i < count; ++i) {
      const int height = !sound ? 4 : std::max(4, wave[i] * (3 + wave[(i + beat) % count] % 5) / 7);
      const bool passed = phase == 2 && i % 5 == beat % 5;
      it_.filled_rectangle(58 + i * step, 150 - height / 2, 5, height, sound || passed ? i < 13 ? color_->label : color_->accent : color_->bar_off);
    }
    text(58, 186, font_.label, color_->detail, TextAlign::BASELINE_LEFT, phase == 1 ? "SPRICH JETZT" : "TIPPEN BEENDET");
  }

  void authorization() {
    frame(standard_palette, "ZUGANG", clock(), "HA");
    heading("AUTORISIERUNG");
    words(upper(s_.authorization));
    row("VERWALTUNG", "IN HA");
  }

  void denied() {
    frame(red_palette, "ZUGANG", clock(), "FEHLER");
    heading("ANFRAGE");
    words(akudiko_feedback::text_of(s_.failure));
    draw_bar(it_, *color_, 10);
    if (s_.failure == akudiko_feedback::Failure::service) row("GESTÖRT");
    else if (!s_.refusal.empty()) row(s_.refusal);
  }

  void confirmed() {
    frame(green_palette, "ZUGANG", clock(), "BEREIT");
    heading("ANFRAGE");
    words("BESTÄTIGT");
    draw_bar(it_, *color_, 10);
  }

  void connection() {
    frame(standard_palette, "NETZWERK", clock(), s_.online ? "BEREIT" : "WARTEN");
    heading("VERBINDUNG");
    words(s_.online ? "HA VERBUNDEN" : "HA OFFLINE");
    draw_bar(it_, *color_, (s_.wifi ? 4 : 0) + (s_.online ? 3 : 0) + (s_.assist ? 3 : 0));
    row(s_.time_valid ? "ZEIT OK" : "ZEIT --", s_.assist ? "ASSIST OK" : "ASSIST --");
  }

  void house_alert(const Palette &color, const char *level) {
    frame(color, "SYSTEMALARM", clock(), "ALARM");
    heading("HAUSALARM");
    big(level);
    draw_bar(it_, *color_, 10);
    // Speaking pauses the tone of this device, for example to end the alert.
    const int phase = s_.voice_phase;
    row(phase == 0 ? "TIPPEN: SPRECHEN" : phase == 1 ? "ICH HÖRE ZU" : phase == 5 ? "MOMENT ..." : "VERARBEITUNG");
  }

  void wake_alarm() {
    frame(standard_palette, "WECKER", s_.time_valid ? format("%02d.%02d.", s_.day, s_.month) : "", "ALARM");
    heading("WECKER KLINGELT");
    big(clock());
    button(snooze_button, color_->accent, "5 MIN");
    button(stop_button, color_->primary, "STOPP");
  }

  Display &it_;
  const Fonts &font_;
  const State &s_;
  const Palette *color_{&standard_palette};
  bool marked_{false};               // heading of a view without a frame in the colour of a failure or a success
  Color mark_;
  std::string corner_;               // right end of the header with two angles
};

inline void render(Display &it, const Fonts &fonts, const State &state, View view) {
  Screen(it, fonts, state).draw(view);
}

// Drawn above every view while private mode is on.
inline void private_badge(Display &it, const Fonts &fonts, Color label) {
  using namespace akudiko_lcars;
  const Color red(225, 0, 0);
  constexpr Box box{86, 5, 68, 20};
  Box{box.x - 2, box.y - 2, box.width + 4, box.height + 4}.draw(it, ground);
  box.draw(it, red);
  it.print(box.x + box.width / 2, box.y + (box.height + fonts.label->get_capheight()) / 2, fonts.label, label,
           TextAlign::BASELINE_CENTER, "PRIVAT", red);
}

struct UpcomingAlarm { int slot, minute, wait; };  // wait in minutes

// Active alarms in the order in which they ring.
inline std::vector<UpcomingAlarm> upcoming_alarms(const akudiko_alarm::Schedule *schedules, int count, int weekday,
                                                  int minute) {
  std::vector<UpcomingAlarm> result;
  for (int i = 0; i < count; ++i) {
    const auto &schedule = schedules[i];
    if (!schedule.enabled) continue;
    for (int offset = 0; offset <= 7; ++offset) {
      const int wait = offset * 1440 + schedule.minute - minute;
      if (wait <= 0 || (schedule.days && !(schedule.days & (1 << ((weekday + offset) % 7))))) continue;
      result.push_back({i, schedule.minute, wait});
      break;
    }
  }
  std::stable_sort(result.begin(), result.end(),
                   [](const UpcomingAlarm &a, const UpcomingAlarm &b) { return a.wait < b.wait; });
  return result;
}
}  // namespace akudiko_screens
