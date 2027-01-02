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
      case Item::voice_volume: return loudness();
      case Item::alarm_volume: return level("WECKER", v_.alarm_volume, "TIPPEN ODER ZIEHEN");
      case Item::brightness: return level("HELLIGKEIT", v_.brightness, "TIPPEN ODER ZIEHEN");
      case Item::cutoff: return level("SCHWELLE COMPUTER", v_.cutoff, "TIPPEN ODER ZIEHEN");
      case Item::okay_cutoff: return level("SCHWELLE AKUDIKO", v_.okay_cutoff, "TIPPEN ODER ZIEHEN");
      case Item::design: return design();
      case Item::wake_word:
        title("AKTIVIERUNGSWORT");
        return words(v_.wake_word == "Computer" ? "COMPUTER" : v_.wake_word == "Hey Akudiko" ? "HEY AKUDIKO" : "BEIDE");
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
      case Item::phone:
        title("IPHONE");
        words("ANLERNEN");
        return hint("ÄNDERN: ÖFFNEN");
      case Item::doorbell:
        title("KLINGEL");
        words("ANLERNEN");
        return hint("ÄNDERN: ÖFFNEN");
      case Item::radio:
        title("RADIO");
        words(v_.radio.empty() ? "ALLE SENDER" : reduced ? v_.radio : upper(v_.radio));
        return hint("ÄNDERN: NÄCHSTE");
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
  // Volume of speech in dB. The segments above 0 dB, where it may distort, have their own colour.
  void loudness() {
    const auto &slider = akudiko_settings::slider;
    const auto range = akudiko_settings::range_of(akudiko_settings::Item::voice_volume);
    const float value = slider.active() ? slider.value() : v_.voice_volume;
    const int shown = static_cast<int>(std::lround(value));
    const int count = static_cast<int>(std::lround((range.end - range.start) / range.step));
    const int lit = static_cast<int>(std::lround((value - range.start) / range.step));
    const int clean = static_cast<int>(std::lround(-range.start / range.step));
    title("SPRACHAUSGABE");
    big(shown > 0 ? format("+%d", shown) : std::to_string(shown), "DB");
    constexpr int space = 3;
    const auto &bar = level_bar;
    if (reduced) {
      draw_dots(it_, *color_, lit, count);
      return hint(shown > 0 ? "KANN VERZERREN" : "TIPPEN ODER ZIEHEN");
    }
    for (int i = 0; i < count; ++i) {
      const int from = bar.x + i * (bar.width + space) / count, to = bar.x + (i + 1) * (bar.width + space) / count - space;
      it_.filled_rectangle(from, bar.y, to - from, bar.height,
                           i >= lit ? color_->bar_off : i < clean ? color_->bar : offline);
    }
    hint(shown > 0 ? "KANN VERZERREN" : "TIPPEN ODER ZIEHEN");
  }
  void design() {
    title("DESIGN");
    if (!reduced) {
      words(akudiko_settings::design_names[v_.design]);
      return hint("ÄNDERN: NÄCHSTES");
    }
    int y = 90;
    for (const char *name : akudiko_settings::design_names) {
      const bool chosen = name == akudiko_settings::design_names[v_.design];
      disc(left + 8, y - 5, chosen ? 5.5f : 3, chosen ? signal_color : color_->bar_off);
      text(left + 24, y, font_.label, chosen ? color_->value : color_->detail, TextAlign::BASELINE_LEFT, name);
      y += 17;
    }
  }
  void screen() {
    const bool shown = !(v_.hidden & (1u << page_order[menu_.screen()]));
    heading("SCREENS", format("%d/%d", menu_.screen_number(v_.missing), menu_.screens(v_.missing)));
    words(akudiko_settings::page_names[menu_.screen()]);
    draw_bar(it_, *color_, shown ? 10 : 0);
    hint(shown ? "WIRD ANGEZEIGT" : "AUSGEBLENDET");
  }

  const akudiko_settings::Menu &menu_;
  const akudiko_settings::Values &v_;
};
}  // namespace akudiko_screens
