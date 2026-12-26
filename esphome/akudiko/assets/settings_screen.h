#pragma once
#include "screens.h"
#include "settings.h"

// Settings menu. Only drawing.
namespace akudiko_screens {
class SettingsScreen : public Screen {
 public:
  SettingsScreen(Display &it, const Fonts &fonts, const State &state, const akudiko_settings::Menu &menu,
                 const akudiko_settings::Values &values)
      : Screen(it, fonts, state), menu_(menu), v_(values) {}

  void draw() {
    using akudiko_settings::Item;
    frame(standard_palette, "SETUP", clock(), "FERTIG");
    const bool level_shown = !menu_.in_screens() && akudiko_settings::range_of(menu_.item()).valid();
    segment_labels("WEITER", level_shown ? "" : "ÄNDERN");
    if (menu_.in_screens()) return screen();
    switch (menu_.item()) {
      case Item::voice_volume: return level("SPRACHAUSGABE", v_.voice_volume, "TIPPEN ODER ZIEHEN");
      case Item::alarm_volume: return level("WECKER", v_.alarm_volume, "TIPPEN ODER ZIEHEN");
      case Item::brightness: return level("HELLIGKEIT", v_.brightness, "TIPPEN ODER ZIEHEN");
      case Item::cutoff: return level("SCHWELLE COMPUTER", v_.cutoff, "TIPPEN ODER ZIEHEN");
      case Item::okay_cutoff: return level("SCHWELLE AKUDIKO", v_.okay_cutoff, "TIPPEN ODER ZIEHEN");
      case Item::wake_word:
        title("AKTIVIERUNGSWORT");
        words(v_.wake_word == "Computer" ? "COMPUTER" : v_.wake_word == "Hey Akudiko" ? "HEY AKUDIKO" : "BEIDE");
        return hint(v_.okay_model ? "" : "AKUDIKO: KEIN MODELL");
      case Item::training:
        title("HEY AKUDIKO");
        words("ANLERNEN");
        return hint("ÄNDERN: ÖFFNEN");
      case Item::language:
        title("COMPUTER");
        words(v_.language == "Deutsch" ? "DEUTSCH" : v_.language == "Englisch (US)" ? "ENGLISCH" : "BEIDE");
        return hint("AUSSPRACHE");
      case Item::noise_filter:
        title("RAUSCHFILTER");
        words(upper(v_.noise_filter));
        return hint("FÜR SPRACHERKENNUNG");
      case Item::comparison:
        title("RAUSCHFILTER");
        words("FILTERTEST");
        return hint("ÄNDERN: ÖFFNEN");
      case Item::screens:
        title("ANZEIGE");
        words("SCREENS");
        return hint("ÄNDERN: ÖFFNEN");
    }
  }

 private:
  void title(const std::string &name) {
    heading(name, format("%d/%d", menu_.item_number(), akudiko_settings::item_count));
  }
  void hint(const std::string &value) {
    text(left, 184, font_.label, color_->detail, TextAlign::BASELINE_LEFT, value);
  }
  void level(const char *name, float percent, const char *change) {
    if (akudiko_settings::slider.active()) percent = akudiko_settings::slider.value();
    title(name);
    big(format("%.0f", percent), "%");
    draw_bar(it_, *color_, static_cast<int>(std::lround(percent / 10.0f)));
    hint(change);
  }
  void screen() {
    const bool shown = !(v_.hidden & (1u << page_order[menu_.screen()]));
    heading("SCREENS", format("%d/%d", menu_.screen_number(), menu_.screen_count));
    words(akudiko_settings::page_names[menu_.screen()]);
    draw_bar(it_, *color_, shown ? 10 : 0);
    hint(shown ? "WIRD ANGEZEIGT" : "AUSGEBLENDET");
  }

  const akudiko_settings::Menu &menu_;
  const akudiko_settings::Values &v_;
};
}  // namespace akudiko_screens
