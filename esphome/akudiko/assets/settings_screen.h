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
    segment_labels("WEITER", "ÄNDERN");
    if (menu_.in_screens()) return screen();
    switch (menu_.item()) {
      case Item::voice_volume: return level("SPRACHAUSGABE", v_.voice_volume, "ÄNDERN: +10 %");
      case Item::alarm_volume: return level("WECKER", v_.alarm_volume, "ÄNDERN: +10 %");
      case Item::brightness: return level("HELLIGKEIT", v_.brightness, "ÄNDERN: +10 %");
      case Item::cutoff: return level("SCHWELLE", v_.cutoff, "ÄNDERN: +5 %");
      case Item::language:
        title("COMPUTER");
        words(v_.language == "Deutsch" ? "DEUTSCH" : v_.language == "Englisch (US)" ? "ENGLISCH" : "BEIDE");
        return hint("AKTIVIERUNGSWORT");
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
