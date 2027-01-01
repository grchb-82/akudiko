#pragma once
#include "screens.h"

// Further views of the clock with large digits, readable from a distance. The first view is
// the home page of screens.h; swiping up or down on the clock changes between all of them.
// Only drawing.
namespace akudiko_screens {
enum class ClockView { standard, angle, wide, stacked };
constexpr int clock_views = 4;

inline int next_clock_view(int view, int step) { return (view + step + clock_views) % clock_views; }

// Where the next alarm is shown. Tapping it changes to the next one if several are active.
constexpr Box alarm_fields[clock_views] = {alarm_switch, {42, 158, 170, 38}, {136, 190, 104, 50}, {188, 74, 52, 42}};
inline const Box &alarm_field(int view) { return alarm_fields[std::max(0, std::min(clock_views - 1, view))]; }

struct ClockFonts {
  Font *angle, *wide, *stacked;    // digits, colon and minus only
};

class ClockScreen : public Screen {
 public:
  ClockScreen(Display &it, const Fonts &fonts, const State &state, const ClockFonts &digits)
      : Screen(it, fonts, state), digits_(digits) {}

  void draw(ClockView view) {
    if (view == ClockView::standard) return twin_angles ? twin_home() : home();
    it_.fill(ground);
    // One field turns red while the connection to Home Assistant is missing.
    connection_ = s_.online ? color_->accent : offline;
    if (view == ClockView::angle) slim_angle();
    else if (view == ClockView::wide) wide();
    else stacked();
  }

 private:
  static constexpr const char *ready = "BEREIT";

  bool alarm() const { return s_.next_alarm >= 0; }
  std::string alarm_name() const { return s_.alarm_count > 1 ? format("WECKER %d", s_.next_slot + 1) : "WECKER"; }
  std::string next_time() const { return format("%02d:%02d", s_.next_alarm / 60, s_.next_alarm % 60); }
  std::string weekday() const { return s_.time_valid ? weekday_name(s_.weekday) : "--"; }
  std::string date() const { return s_.time_valid ? format("%02d.%02d.", s_.day, s_.month) : "--.--."; }
  std::string hours() const { return s_.time_valid ? format("%02d", s_.hour) : "--"; }
  std::string minutes() const { return s_.time_valid ? format("%02d", s_.minute) : "--"; }
  int elapsed(int count) const { return s_.time_valid ? s_.second * count / 60 + 1 : 0; }

  void field(const Box &box, Color color) { box.draw(it_, color); }
  void label(int x, int y, Font *font, TextAlign align, const std::string &value, Color background) {
    text(x, y, font, ground, align, value, background);
  }
  // Bar of the seconds, from left to right or from bottom to top.
  void seconds(const Box &area, int count, bool upwards) {
    const int segment = ((upwards ? area.height : area.width) + gap) / count - gap;
    for (int i = 0; i < count; ++i) {
      const Color color = i < elapsed(count) ? color_->bar : color_->bar_off;
      const int offset = i * (segment + gap);
      if (upwards) it_.filled_rectangle(area.x, area.y + area.height - offset - segment, area.width, segment, color);
      else it_.filled_rectangle(area.x + offset, area.y, segment, area.height, color);
    }
  }

  // The first view of the designs with two angles.
  void twin_home() {
    frame(standard_palette, long_weekday(s_.time_valid ? s_.weekday : -1), date(), s_.status);
    if (s_.alarm_count > 1) segment_labels(format("%d/%d", s_.alarm_index + 1, s_.alarm_count).c_str(), "");
    text(58, 146, digits_.angle, color_->value, TextAlign::BASELINE_LEFT, clock());
    seconds({58, 153, 160, 6}, 20, false);
    if (on_battery()) gauge(116, 211, low_charge() ? offline : color_->label, color_->bar_off, ground);
    if (!alarm()) return;
    akudiko_smooth::disc(it_, 62, 175, 3, color_->label, ground);
    text(70, 182, font_.value, color_->label, TextAlign::BASELINE_LEFT, alarm_name());
    text(216, 182, font_.value, color_->value, TextAlign::BASELINE_RIGHT, next_time());
  }

  // The usual angle with a slim frame.
  void slim_angle() {
    constexpr Box panel{30, 44, 210, 153};
    constexpr int radius = 16;
    field({0, 0, 150, 80}, color_->primary);
    field({154, 0, 86, 44}, color_->secondary);
    field({0, 84, 30, 39}, connection_);
    field({0, 127, 30, 36}, color_->highlight);
    field({0, 167, 112, 73}, color_->secondary);
    field({116, 197, 124, 43}, color_->primary);
    it_.filled_rectangle(panel.x + radius, panel.y, panel.width - radius, panel.height, ground);
    it_.filled_rectangle(panel.x, panel.y + radius, radius, panel.height - 2 * radius, ground);
    it_.filled_circle(panel.x + radius, panel.y + radius, radius, ground);
    it_.filled_circle(panel.x + radius, panel.y + panel.height - radius - 1, radius, ground);

    label(145, 40, font_.label, TextAlign::BASELINE_RIGHT, weekday(), color_->primary);
    label(159, 40, font_.label, TextAlign::BASELINE_LEFT, date(), color_->secondary);
    text(40, 132, digits_.angle, color_->value, TextAlign::BASELINE_LEFT, clock());
    seconds({42, 146, 171, 8}, 10, false);
    if (alarm()) {
      // With its number the name needs the smaller font.
      text(42, 187, s_.alarm_count > 1 ? font_.value : font_.title, color_->unit, TextAlign::BASELINE_LEFT, alarm_name());
      text(right, 187, font_.title, color_->detail, TextAlign::BASELINE_RIGHT, next_time());
    }
    label(126, 215, font_.label, TextAlign::BASELINE_LEFT, s_.status, color_->primary);
    charge_segment({0, 201, 112, 39}, color_->accent, 106, 215);
  }

  // The time takes the whole width.
  void wide() {
    constexpr int baseline = 162;
    field({0, 0, 112, 50}, color_->primary);
    field({116, 0, 124, 50}, color_->secondary);
    field({0, 54, 70, 10}, connection_);
    field({74, 54, 60, 10}, color_->primary);
    field({138, 54, 102, 10}, color_->highlight);
    label(106, 45, font_.value, TextAlign::BASELINE_RIGHT, weekday(), color_->primary);
    label(122, 45, font_.value, TextAlign::BASELINE_LEFT, date(), color_->secondary);

    // The colon stays in the middle, whatever the digits are.
    const int colon = width(digits_.wide, ":");
    const int start = (size - colon) / 2;
    text(start, baseline, digits_.wide, color_->value, TextAlign::BASELINE_RIGHT, hours());
    text(start, baseline, digits_.wide, color_->value, TextAlign::BASELINE_LEFT, ":");
    text(start + colon, baseline, digits_.wide, color_->value, TextAlign::BASELINE_LEFT, minutes());
    seconds({22, 176, 196, 10}, 10, false);

    const int line = on_battery() ? 211 : 214;     // the charge needs the space below
    if (alarm()) {
      const Box &time = alarm_field(int(ClockView::wide));
      field({0, 190, 132, 50}, color_->secondary);
      field(time, color_->accent);
      label(126, line, font_.value, TextAlign::BASELINE_RIGHT, s_.status == ready ? alarm_name() : s_.status,
            color_->secondary);
      label(142, line, font_.value, TextAlign::BASELINE_LEFT, next_time(), color_->accent);
    } else {
      field({0, 190, size, 50}, color_->secondary);
      label(size / 2, line, font_.value, TextAlign::BASELINE_CENTER, s_.status, color_->secondary);
    }
    charge_segment({0, 219, size, 21}, color_->primary, 150, 233);
  }

  // Hours above minutes between two columns.
  void stacked() {
    constexpr int column = 52, second_column = size - column;
    field({0, 0, column, 70}, color_->primary);
    field({0, 74, column, 42}, connection_);
    field({0, 120, column, 42}, color_->highlight);
    field({0, 166, column, 74}, color_->secondary);
    label(column - 6, 101, font_.label, TextAlign::BASELINE_RIGHT, weekday(), connection_);
    label(column - 6, 147, font_.label, TextAlign::BASELINE_RIGHT, date(), color_->highlight);
    if (on_battery()) {
      const Color color = low_charge() ? offline : color_->secondary;
      field({0, 166, column, 74}, color);
      label(column - 4, 184, font_.label, TextAlign::BASELINE_RIGHT, charge(), color);
    }

    text(size / 2, 114, digits_.stacked, color_->value, TextAlign::BASELINE_CENTER, hours());
    text(size / 2, 214, digits_.stacked, clock_minutes, TextAlign::BASELINE_CENTER, minutes());

    field({second_column, 0, column, 70}, color_->secondary);
    field({second_column, 170, column, 70}, color_->primary);
    const std::string note = s_.status != ready ? s_.status
                             : s_.alarm_count > 1 ? format("%d/%d", s_.alarm_index + 1, s_.alarm_count) : "";
    if (!alarm() && note.empty()) return seconds({second_column, 74, column, 92}, 8, true);
    const Box &next = alarm_field(int(ClockView::stacked));
    field(next, color_->accent);
    const auto line = [&](int y, const std::string &value) {
      label(next.x + 5, y, font_.label, TextAlign::BASELINE_LEFT, value, color_->accent);
    };
    if (!alarm()) line(101, note);
    else if (note.empty()) line(101, next_time());
    else line(92, note), line(110, next_time());
    seconds({second_column, 120, column, 46}, 5, true);
  }

  const ClockFonts &digits_;
  Color connection_;
};
}  // namespace akudiko_screens
