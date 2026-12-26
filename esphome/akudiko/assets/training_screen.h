#pragma once
#include "screens.h"
#include "training.h"

// Page "Anlernen" of the settings. Only drawing.
namespace akudiko_screens {
class TrainingScreen : public Screen {
 public:
  TrainingScreen(Display &it, const Fonts &fonts, const State &state, const akudiko_training::Session &session,
                 bool model, float cutoff)
      : Screen(it, fonts, state), p_(session), model_(model), cutoff_(cutoff) {}

  void draw() {
    using akudiko_training::Phase;
    const bool listening = p_.phase() == Phase::listen || p_.phase() == Phase::test_listen;
    frame(p_.phase() == Phase::failed ? red_palette : standard_palette, "ANLERNEN", clock(),
          p_.phase() == Phase::ready || p_.phase() == Phase::failed ? "ZURÜCK" : "ENDE");
    switch (p_.phase()) {
      case Phase::loading:
        heading("OKAY AKUDIKO");
        return words("WARTE AUF HA");
      case Phase::failed:
        heading("ABGEBROCHEN");
        return words(p_.problem());
      case Phase::ready: {
        const auto &person = p_.persons()[p_.person()];
        segment_labels(model_ ? "TEST" : "", "START");
        heading("PERSON", format("%d/%d", p_.person() + 1, int(p_.persons().size())));
        words(upper(cut(font_.value, person.name, right - left)));
        draw_bar(it_, *color_, std::min(10, person.count / 2));
        text(left, 168, font_.label, color_->value, TextAlign::BASELINE_LEFT, format("%d AUFNAHMEN", person.count));
        return hint(p_.persons().size() > 1 ? "ANTIPPEN: ANDERE" : "");
      }
      case Phase::finished:
        segment_labels("", "WEITERE");
        heading("OKAY AKUDIKO", format("%d/%d", p_.take(), akudiko_training::takes));
        words("FERTIG");
        draw_bar(it_, *color_, 10);
        return hint("AUFNAHMEN IN HA");
      case Phase::test_done:
        segment_labels("TEST", p_.suggestion(cutoff_) != cutoff_ ? "ÄNDERN" : "");
        heading("TEST", format("SCHWELLE %.0f %%", cutoff_));
        big(std::to_string(p_.hits()), format("VON %d", akudiko_training::test_rounds));
        draw_bar(it_, *color_, p_.hits());
        return hint(p_.hits() >= 9 ? "SCHWELLE PASST" : format("BESSER %.0f %%", p_.suggestion(cutoff_)));
      case Phase::test_prepare:
      case Phase::test_listen:
        heading("TEST", format("%d/%d", p_.round() + 1, akudiko_training::test_rounds));
        return prompt(listening, p_.hits(), format("%d ERKANNT", p_.hits()));
      default: break;
    }
    heading(akudiko_training::situations[p_.situation()], format("%d/%d", p_.take() + 1, akudiko_training::takes));
    const int seconds = p_.countdown(s_.now_ms);
    if (p_.phase() == Phase::rejected) {
      words(akudiko_training::text_of(p_.verdict()));
      draw_bar(it_, *color_, p_.take() / 2);
      return hint("NOCHMAL");
    }
    if (seconds) {
      big(std::to_string(seconds), "S");
      draw_bar(it_, *color_, p_.take() / 2);
      return hint(akudiko_training::advice[p_.situation()]);
    }
    prompt(listening, p_.take() / 2, "OKAY AKUDIKO");
  }

 private:
  void hint(const std::string &value) {
    text(left, 184, font_.label, color_->detail, TextAlign::BASELINE_LEFT, value);
  }
  // Recognisable from a distance: the large field is filled while the device listens.
  void prompt(bool listening, int level, const std::string &note) {
    const Color color = listening ? offline : color_->bar_off;
    button_shape({left, 82, 147, 48}, color);
    text(left + 73, 117, font_.title, listening ? black : color_->detail, TextAlign::BASELINE_CENTER,
         listening ? "SPRICH" : "MOMENT", color);
    draw_bar(it_, *color_, level);
    hint(note);
  }

  const akudiko_training::Session &p_;
  const bool model_;
  const float cutoff_;
};
}  // namespace akudiko_screens
