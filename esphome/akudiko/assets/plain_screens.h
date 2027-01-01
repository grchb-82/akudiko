#pragma once
#include "screens.h"

// Views that look different without a frame ("Reduktion", see skin.h). All others are the views
// of LCARS, drawn with the frameless parts of screens.h. Only drawing; the buttons have the same
// places in both.
namespace akudiko_screens {
constexpr int plain_clock_views = 2;  // hands, large digits
// Where the next alarm was drawn on the clock; tapping it changes to the next one if several are
// active.
inline Box plain_alarm_field{0, 0, 0, 0};

class PlainScreen : public Screen {
 public:
  using Screen::Screen;

  void clock(int view, Font *digits) {
    color_ = &standard_palette;
    it_.fill(ground);
    if (view == 0) hands();
    else large(digits);
  }

  void draw(View view) {
    color_ = &standard_palette;
    switch (view) {
      case View::climate: return climate();
      case View::voice: return voice();
      case View::red_alert: return house_alert(akudiko_skin::red, "Roter");
      case View::yellow_alert: return house_alert(akudiko_skin::yellow, "Gelber");
      case View::wake_alarm: return wake_alarm();
      default: return Screen::draw(view);
    }
  }

 protected:
  static constexpr int centre = 120;

  void middle(int y, Font *font, Color color, const std::string &value) {
    text(centre, y, font, color, TextAlign::BASELINE_CENTER, value);
  }
  // Point on a circle; the angle counts clockwise from the top.
  static float across(float degrees, float radius) { return centre - 0.5f + radius * std::sin(degrees * 0.0174533f); }
  static float down(float degrees, float radius) { return centre - 0.5f - radius * std::cos(degrees * 0.0174533f); }

  // Something that needs attention replaces the date.
  bool attention() const { return s_.status != "BEREIT"; }
  std::string date() const {
    return s_.time_valid ? format("%s %02d.%02d.", weekday(), s_.day, s_.month) : "--.--.";
  }
  const char *weekday() const {
    static constexpr const char *names[] = {"Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"};
    return s_.weekday >= 0 && s_.weekday < 7 ? names[s_.weekday] : "--";
  }
  std::string temperature() const {
    return s_.climate_ready && std::isfinite(s_.actual) ? decimal(s_.actual) + "°" : "";
  }
  void head(int y) { middle(y, font_.label, attention() ? signal_color : color_->detail, attention() ? s_.status : date()); }
  Color charge_colour() const { return low_charge() ? signal_color : color_->detail; }
  // A small cell with its level, and the percentage.
  void cell(int x, int baseline) {
    constexpr int length = 20, height = 10;
    const Color color = charge_colour();
    const int start = x - (length + 8 + width(font_.label, charge())) / 2, top = baseline - height;
    akudiko_smooth::box(it_, start, top, length, height, 3, color, ground);
    akudiko_smooth::box(it_, start + 1, top + 1, length - 2, height - 2, 2, ground, color);
    it_.filled_rectangle(start + length + 1, top + 3, 2, height - 6, color);
    it_.filled_rectangle(start + 3, top + 3, std::max(1, (length - 6) * s_.charge / 100), height - 6, color);
    text(start + length + 8, baseline, font_.label, color, TextAlign::BASELINE_LEFT, charge());
  }
  void next_alarm(int y) {
    if (s_.next_alarm < 0) return;
    plain_alarm_field = {centre - 50, y - 24, 100, 40};
    const std::string name = s_.alarm_count > 1 ? format("Wecker %d", s_.next_slot + 1) : "Wecker";
    middle(y, font_.label, color_->detail, name + format(" %02d:%02d", s_.next_alarm / 60, s_.next_alarm % 60));
  }

  // ---- Clock --------------------------------------------------------------------
  void hands() {
    for (int hour = 0; hour < 12; ++hour) {
      const bool quarter = hour % 3 == 0;
      disc(across(hour * 30, 106), down(hour * 30, 106), quarter ? 4.5f : 2.2f, color_->value);
    }
    const float minutes = s_.minute * 6, hours = (s_.hour % 12) * 30 + s_.minute * 0.5f;
    information(hours, minutes);
    if (!s_.time_valid) return;
    disc(across(s_.second * 6, 106), down(s_.second * 6, 106), 6.5f, signal_color);
    // The wider hand covers the edges of the other one.
    hand(minutes, 88, 5);
    hand(hours, 58, 9);
    disc(centre - 0.5f, centre - 0.5f, 8, color_->value);
  }
  // Date with temperature and the next alarm keep out of the way of the hands: they take the two
  // of four places that are farthest from both.
  void information(float hours, float minutes) {
    const auto apart = [](float a, float b) { return std::fabs(std::remainder(a - b, 360.0f)); };
    int best = 0, second = 1;
    float space[4];
    for (int i = 0; i < 4; ++i) space[i] = s_.time_valid ? std::min(apart(i * 90, hours), apart(i * 90, minutes)) : -i;
    for (int i = 1; i < 4; ++i) if (space[i] > space[best] + 1) best = i;
    if (second == best) second = 0;
    for (int i = 0; i < 4; ++i) if (i != best && space[i] > space[second] + 1) second = i;
    const std::string warmth = temperature();
    lines(best, attention() ? s_.status : date(), warmth, attention());
    if (on_battery()) cell(place(best).x, place(best).y + (warmth.empty() ? 24 : 33));
    if (s_.next_alarm < 0) return;
    const Point at = place(second);
    plain_alarm_field = {at.x - 40, at.y - 25, 80, 50};
    lines(second, s_.alarm_count > 1 ? format("WECKER %d", s_.next_slot + 1) : "WECKER",
          format("%02d:%02d", s_.next_alarm / 60, s_.next_alarm % 60), false);
  }
  // At the top, right, bottom or left.
  struct Point { int x, y; };
  static Point place(int side) {
    return {centre + (side == 1 ? 58 : side == 3 ? -58 : 0), centre + (side == 0 ? -56 : side == 2 ? 56 : 0)};
  }
  void lines(int side, const std::string &first, const std::string &second, bool marked) {
    const auto [x, y] = place(side);
    text(x, second.empty() ? y + 5 : y - 3, font_.label, marked ? signal_color : color_->detail, TextAlign::BASELINE_CENTER, first);
    text(x, y + 16, font_.value, color_->value, TextAlign::BASELINE_CENTER, second);
  }
  void hand(float degrees, float length, float width) {
    akudiko_smooth::line(it_, centre - 0.5f, centre - 0.5f, across(degrees, length), down(degrees, length), width,
                         color_->value, ground);
  }
  // Readable from a distance.
  void large(Font *digits) {
    head(56);
    if (on_battery()) cell(centre, 35);
    middle(143, digits, color_->value, Screen::clock());
    constexpr int dots = 10, step = 16;
    for (int i = 0; i < dots; ++i) {
      const bool now = s_.time_valid && i == s_.second / 6;
      disc(centre - (dots - 1) * step / 2.0f + i * step, 164, now ? 5.5f : 3, now ? signal_color : color_->bar_off);
    }
    middle(194, font_.value, color_->value, temperature());
    next_alarm(214);
  }

  // ---- Room climate ---------------------------------------------------------------
  void climate() {
    it_.fill(ground);
    text(left, 44, font_.label, color_->detail, TextAlign::BASELINE_LEFT, "RAUMKLIMA");
    text(198, 44, font_.label, color_->detail, TextAlign::BASELINE_RIGHT, Screen::clock());
    const bool measured = s_.climate_ready && std::isfinite(s_.actual), target = s_.climate_ready && std::isfinite(s_.target);
    big_at(105, measured ? decimal(s_.actual) : "--,-", "°C");
    if (measured) scale(s_.actual);
    text(left, 152, font_.value, color_->value, TextAlign::BASELINE_LEFT, target ? "Soll " + decimal(s_.target) : "Soll --,-");
    if (!s_.climate_preset.empty()) {
      text(212, 152, font_.label, color_->detail, TextAlign::BASELINE_RIGHT, cut(font_.label, s_.climate_preset, 68));
      side_key(142, "MODUS", color_->value);
    }
    if (!s_.climate_notice.empty()) {
      text(left, 188, font_.label, signal_color, TextAlign::BASELINE_LEFT, cut(font_.label, s_.climate_notice, 140));
    } else if (target && s_.climate_adjustable && !s_.climate_busy) {
      sign_button(climate_minus, color_->bar_off, false);
      sign_button(climate_plus, color_->value, true);
    } else {
      text(left, 188, font_.label, color_->detail, TextAlign::BASELINE_LEFT,
           !s_.online ? "HA OFFLINE" : s_.climate_busy ? "ÜBERTRAGUNG" : s_.climate_switchable && !s_.climate_on ? "AUSGESCHALTET"
                      : !target ? "KEIN SOLLWERT" : "NUR ANZEIGE");
    }
    if (s_.climate_switchable) {
      disc(45, 200, 6, s_.climate_on ? signal_color : color_->bar_off);
      text(45, 187, font_.label, color_->value, TextAlign::BASELINE_CENTER, s_.climate_on ? "AN" : "AUS");
    }
  }
  void big_at(int y, const std::string &value, const std::string &unit) {
    text(left, y, font_.big, color_->value, TextAlign::BASELINE_LEFT, value);
    text(left + width(font_.big, value) + 6, y - 21, font_.value, color_->detail, TextAlign::BASELINE_LEFT, unit);
  }
  // 15 to 25 °C; the dot next to the temperature stands out.
  void scale(float value) {
    constexpr int dots = 11;
    const int current = std::max(0, std::min(dots - 1, int(std::lround(value)) - 15));
    for (int i = 0; i < dots; ++i)
      disc(left + 4 + i * 13.6f, 124, i == current ? 5.5f : 3, i == current ? signal_color : color_->bar_off);
  }

  // ---- Voice ---------------------------------------------------------------------
  // The dots of a loudspeaker; those that stand out show what is going on.
  void voice() {
    it_.fill(ground);
    const int phase = s_.voice_phase, beat = s_.now_ms / 500 % 4;
    for (int row = -5; row <= 4; ++row)
      for (int column = -6; column <= 6; ++column) {
        const int x = centre + column * 15, y = 102 + row * 15;
        if (std::hypot(x - centre, y - centre) > 104) continue;
        const bool lit = phase == 1 || phase == 3 ? std::abs(row) <= loudness(column + beat) && std::abs(column) <= 5
                         : phase == 2 ? column == beat * 3 - 4 : false;
        disc(x, y, lit ? 4.8f : 3, lit ? phase == 3 ? color_->value : signal_color : color_->bar_off);
      }
    middle(200, font_.value, color_->value,
           phase == 1 ? "ICH HÖRE ZU" : phase == 2 ? "VERARBEITUNG" : phase == 3 ? "ANTWORT" : "MOMENT");
    middle(219, font_.label, color_->detail, "TIPPEN: STOPP");
  }
  static int loudness(int column) {
    static constexpr int heights[] = {1, 3, 2, 4, 2, 3, 1};
    return heights[(column % 7 + 7) % 7];
  }

  // ---- Alarms ---------------------------------------------------------------------
  // Nothing else is shown: the whole display has the colour of the alert.
  void house_alert(const akudiko_skin::Colours &colours, const char *level) {
    akudiko_skin::fill_with(colours);
    it_.fill(ground);
    text(46, 112, font_.title, color_->value, TextAlign::BASELINE_LEFT, level);
    text(46, 146, font_.title, color_->value, TextAlign::BASELINE_LEFT, "Alarm");
    if (s_.now_ms / 1000 % 2 == 0) disc(178, 103, 15, color_->value);
    else akudiko_smooth::ring(it_, 178, 103, 13.5f, 3, color_->value, ground);
    text(46, 62, font_.label, color_->detail, TextAlign::BASELINE_LEFT, Screen::clock());
    // Speaking pauses the tone of this device, for example to end the alert.
    const int phase = s_.voice_phase;
    text(46, 180, font_.value, color_->value, TextAlign::BASELINE_LEFT,
         phase == 0 ? "TIPPEN: SPRECHEN" : phase == 1 ? "ICH HÖRE ZU" : phase == 5 ? "MOMENT ..." : "VERARBEITUNG");
  }
  void wake_alarm() {
    it_.fill(ground);
    text(left, 60, font_.label, color_->detail, TextAlign::BASELINE_LEFT, "WECKER");
    disc(180, 55, 7, signal_color);
    text(left, 115, font_.big, color_->value, TextAlign::BASELINE_LEFT, Screen::clock());
    button(snooze_button, color_->bar_off, "5 MIN");
    button(stop_button, color_->value, "STOPP");
  }
};
}  // namespace akudiko_screens
