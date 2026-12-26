#pragma once
#include "reminder.h"
#include "screens.h"

// Reminder of an appointment on the clock page. Only drawing.
namespace akudiko_screens {
class ReminderScreen : public Screen {
 public:
  ReminderScreen(Display &it, const Fonts &fonts, const State &state, const akudiko_reminder::Note &note)
      : Screen(it, fonts, state), n_(note) {}

  void draw() {
    frame(standard_palette, "TERMIN", clock(), "OK");
    const bool tomorrow = n_.when == "MORGEN";
    const int minutes = n_.minutes(s_.now_ms);
    heading("ERINNERUNG", tomorrow || minutes > 120 ? "" : format("IN %d MIN", minutes));
    if (tomorrow) words("MORGEN");
    else big(n_.when);
    it_.filled_rectangle(left, 134, right - left, 3, color_->primary);
    const std::string title = upper(n_.title);
    Font *font = width(font_.value, title) <= 146 ? font_.value : font_.label;
    text(left, 160, font, color_->value, TextAlign::BASELINE_LEFT, cut(font, title, 146));
    text(left, 184, font_.label, color_->detail, TextAlign::BASELINE_LEFT,
         n_.place.empty() ? "ANTIPPEN SCHLIESST" : cut(font_.label, upper(n_.place), 146));
  }

 private:
  const akudiko_reminder::Note &n_;
};
}  // namespace akudiko_screens
