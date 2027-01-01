#pragma once
#include "plain_screens.h"

// Main views of the designs "Vierkreis": clock, room climate, alarm clock, voice and alarms within a ring that
// shows a value. All other views are those without a frame, with a narrow ring. Only drawing.
namespace akudiko_screens {
class RingScreen : public PlainScreen {
 public:
  using PlainScreen::PlainScreen;

  void clock(int view, Font *digits) {
    if (view == 0) time(digits);
    else hands_in_ring();
  }

  void draw(View view) {
    switch (view) {
      case View::climate: return climate();
      case View::clock_alarm: return alarm();
      case View::voice: return voice();
      case View::red_alert: return house_alert(akudiko_skin::is_night ? akudiko_skin::red : akudiko_skin::ring_red, "Roter Alarm");
      case View::yellow_alert: return house_alert(akudiko_skin::ring_yellow, "Gelber Alarm");
      case View::wake_alarm: return wake_alarm();
      default: return PlainScreen::draw(view);
    }
  }

 private:
  // ---- Clock --------------------------------------------------------------------
  void time(Font *digits) {
    ring_ground();
    if (s_.time_valid) akudiko_ring::value(it_, 0, s_.minute * 6 + s_.second * 0.1f, signal_color);
    date_or_status(59);
    two_parts(136, digits, s_.time_valid ? format("%02d", s_.hour) : "--", s_.time_valid ? format("%02d", s_.minute) : "--", 9);
    next_alarm(167);
    if (!on_battery()) return akudiko_ring::sign(it_, size / 2, 196, 32, 4, signal_color);
    // The four circles of the sign show the charge in quarters, clockwise from the top.
    akudiko_ring::sign(it_, 103, 196, 32, (1 << akudiko_battery::lit_quarters(s_.charge)) - 1, signal_color);
    text(127, 202, font_.value, low_charge() ? signal_color : color_->value, TextAlign::BASELINE_LEFT, charge());
  }
  void date_or_status(int y) {
    centred(y, font_.label, attention() ? signal_color : color_->value,
            attention() ? s_.status : s_.time_valid ? normal(long_weekday(s_.weekday)) + format(", %d.%d.", s_.day, s_.month) : "--");
  }
  static std::string normal(const std::string &value) { return spelled(value); }

  void hands_in_ring() {
    using namespace akudiko_ring;
    ring_ground();
    for (int hour = 0; hour < 12; ++hour)
      disc(across(hour * 30, 95), down(hour * 30, 95), hour % 3 ? 2.0f : 4.2f, color_->value);
    if (!s_.time_valid) return;
    value(it_, 0, s_.second * 6, signal_color);
    const float minutes = s_.minute * 6 + s_.second * 0.1f, hours = (s_.hour % 12) * 30 + s_.minute * 0.5f;
    information(hours, minutes);
    akudiko_smooth::line(it_, centre, centre, across(minutes, 80), down(minutes, 80), 5, signal_color, ground);
    akudiko_smooth::line(it_, centre, centre, across(hours, 52), down(hours, 52), 9, color_->value, ground);
    disc(centre, centre, 8, color_->value);
  }

  // ---- Room climate ---------------------------------------------------------------
  // The ring is a scale from 5 to 30 °C: red is the temperature, the white dot is the target.
  static float on_scale(float value) { return (std::max(5.0f, std::min(30.0f, value)) - 5) * 270 / 25; }
  void climate() {
    const bool measured = s_.climate_ready && std::isfinite(s_.actual), target = s_.climate_ready && std::isfinite(s_.target);
    ring_ground();
    if (measured) akudiko_ring::value(it_, 225, std::max(1.0f, on_scale(s_.actual)), signal_color);
    if (target) akudiko_ring::knob(it_, 225 + on_scale(s_.target), akudiko_ring::colours.mark);
    centred(54, font_.label, color_->detail, "RAUMKLIMA");
    const std::string value = measured ? decimal(s_.actual) : "--,-";
    const size_t comma = value.find(',');
    two_parts(116, font_.digits, value.substr(0, comma), value.substr(comma) + "°", 0);
    if (!s_.climate_notice.empty()) centred(145, font_.label, signal_color, s_.climate_notice);
    else centred(145, font_.value, color_->value, target ? "Soll " + decimal(s_.target) : "Soll --,-");
    const auto &fields = climate_fields();
    const bool adjustable = target && s_.climate_adjustable && !s_.climate_busy;
    if (adjustable) {
      sign_key(fields.minus, false);
      sign_key(fields.plus, true);
      if (!s_.climate_preset.empty())
        centred(178, font_.label, color_->value, s_.climate_preset, fields.plus.x - fields.minus.x - fields.minus.width + 4);
    } else {
      centred(178, font_.label, color_->detail, climate_status(target));
    }
    if (s_.climate_switchable) foot_key(s_.climate_on ? "AN" : "AUS", s_.climate_on);
  }
  // The filled button makes it warmer.
  void sign_key(const Box &box, bool plus) {
    const float x = box.x + box.width / 2, y = box.y + box.height / 2;
    disc(x, y, 19, color_->value);
    if (!plus) disc(x, y, 17, ground);
    const Color color = plus ? ground : color_->value;
    akudiko_smooth::line(it_, x - 6, y, x + 6, y, 2.6f, color, plus ? color_->value : ground);
    if (plus) akudiko_smooth::line(it_, x, y - 6, x, y + 6, 2.6f, color, color_->value);
  }
  void foot_key(const std::string &label, bool on) {
    const int length = width(font_.label, label), x = size / 2 - (length + 14) / 2;
    disc(x + 4, 205, 4.5f, on ? signal_color : color_->bar_off);
    text(x + 14, 210, font_.label, color_->value, TextAlign::BASELINE_LEFT, label);
  }

  // ---- Alarm clock ------------------------------------------------------------------
  // The ring is a dial with 24 hours; red is the time until the alarm.
  void alarm() {
    using akudiko_alarm::Field;
    ring_ground();
    const akudiko_alarm::Schedule schedule{s_.alarm_enabled, s_.alarm_minute, s_.alarm_days};
    const int now = s_.hour * 60 + s_.minute;
    const auto next = s_.time_valid ? upcoming_alarms(&schedule, 1, s_.weekday, now) : std::vector<UpcomingAlarm>{};
    std::string note = s_.alarm_enabled ? "" : "AUSGESCHALTET";
    if (!next.empty()) {
      const int wait = next[0].wait;
      akudiko_ring::value(it_, now / 4.0f, std::min(1440, wait) / 4.0f, signal_color);
      akudiko_ring::knob(it_, s_.alarm_minute / 4.0f, akudiko_ring::colours.mark);
      note = wait >= 1440 ? format(wait < 2880 ? "in %d Tag" : "in %d Tagen", wait / 1440)
             : wait >= 60 ? format("in %d h %d min", wait / 60, wait % 60) : format("in %d min", wait);
    }
    centred(48, font_.value, color_->value, format("Wecker %d", s_.slot + 1));
    centred(65, font_.label, color_->detail, note);
    two_parts(121, font_.digits, format("%02d", s_.alarm_minute / 60), format("%02d", s_.alarm_minute % 60), 9);
    // The part that is being changed by swiping is underlined.
    if (s_.alarm_field != Field::none)
      akudiko_smooth::line(it_, s_.alarm_field == Field::hours ? 48 : 128, 131, s_.alarm_field == Field::hours ? 111 : 191, 131, 4,
                           s_.alarm_field == Field::hours ? color_->value : signal_color, ground);
    for (int day = 0; day < 7; ++day) {
      const bool on = s_.alarm_days & (1 << day);
      const int x = size / 2 + (day - 3) * 23, y = 153;
      disc(x, y, 10, on ? signal_color : color_->bar_off);
      if (!on) disc(x, y, 8.4f, ground);
      const char letter[] = {weekday_name(day)[0], 0};
      it_.print(x, y + 5, font_.label, on ? on_colour() : color_->detail, TextAlign::BASELINE_CENTER, letter, on ? signal_color : ground);
    }
    disc(52, 189, 4.5f, color_->value);
    text(61, 194, font_.label, color_->value, TextAlign::BASELINE_LEFT, s_.alarm_beacon ? "BLE" : "HIER");
    toggle(Box{102, 175, 68, 28}, s_.alarm_enabled);
  }
  static Color on_colour() { return akudiko_skin::is_night ? Color(0, 0, 0) : Color(255, 255, 255); }
  void toggle(const Box &box, bool on) {
    const Color field = on ? color_->value : color_->bar_off, label = on ? ground : color_->value;
    akudiko_smooth::box(it_, box.x, box.y, box.width, box.height, 14, field, ground);
    akudiko_smooth::disc(it_, on ? box.x + box.width - 14 : box.x + 14, box.y + 13.5f, 10, on && !akudiko_skin::is_night ? signal_color : ground, field);
    text(on ? box.x + 13 : box.x + 29, box.y + 19, font_.label, label, TextAlign::BASELINE_LEFT, on ? "AN" : "AUS", field);
  }

  // ---- Voice ---------------------------------------------------------------------
  void voice() {
    const int phase = s_.voice_phase, beat = s_.now_ms / 250;
    ring_ground(phase == 2);
    if (phase == 1 || phase == 3) {
      // The rays move while somebody speaks; they do not show the real level.
      const Color color = phase == 1 ? signal_color : akudiko_ring::colours.mark;
      for (int i = 0; i < 60; ++i) {
        const float length = 2.5f + 5 * std::fabs(std::sin(i * 0.52f + beat * 0.9f) * std::cos(i * 0.21f - beat * 0.7f));
        ray(i * 6, 109, 109 + length, color);
      }
    } else if (phase == 2) {
      akudiko_ring::value(it_, beat % 6 * 60, 70, signal_color);
    }
    akudiko_ring::sign(it_, size / 2, 97, 122, phase == 2 ? 1 << beat % 4 : phase == 3 ? 15 : phase == 1 ? 4 : 0, signal_color);
    centred(183, font_.value, color_->value, phase == 1 ? "ICH HÖRE ZU" : phase == 3 ? "ANTWORT" : "Einen Moment");
    centred(203, font_.label, color_->detail, "TIPPEN: STOPP");
  }
  void ray(float degrees, float from, float to, Color color) {
    using akudiko_ring::across, akudiko_ring::down;
    akudiko_smooth::line(it_, across(degrees, from), down(degrees, from), across(degrees, to), down(degrees, to), 3.2f, color,
                         akudiko_ring::colours.face);
  }

  // ---- Alarms ---------------------------------------------------------------------
  void house_alert(const akudiko_skin::Colours &colours, const char *level) {
    akudiko_skin::fill_with(colours);
    it_.fill(ground);
    const int turn = s_.now_ms / 1000 % 2 * 15;
    for (int i = 0; i < 12; ++i) akudiko_ring::arc(it_, i * 30 + 6 + turn, 18, color_->value, ground);
    akudiko_ring::sign(it_, size / 2, 77, 85, 4, color_->value);
    centred(150, font_.title, color_->value, level);
    // Speaking pauses the tone of this device, for example to end the alert.
    const int phase = s_.voice_phase;
    centred(174, font_.label, color_->value,
            phase == 0 ? "Tippen und sprechen" : phase == 1 ? "ICH HÖRE ZU" : phase == 5 ? "Einen Moment" : "VERARBEITUNG");
    centred(195, font_.label, color_->value, Screen::clock());
  }
  void wake_alarm() {
    ring_ground();
    if (s_.now_ms / 1000 % 2 == 0) akudiko_ring::value(it_, 0, 360, signal_color);
    centred(58, font_.value, color_->value, "WECKER");
    two_parts(118, font_.digits, s_.time_valid ? format("%02d", s_.hour) : "--", s_.time_valid ? format("%02d", s_.minute) : "--", 9);
    // Drawn within the fields of the other designs, but clear of the ring.
    button(Box{50, 140, 76, 42}, color_->bar_off, "5 MIN");
    button(Box{140, 140, 62, 42}, signal_color, "STOPP");
  }
};
}  // namespace akudiko_screens
