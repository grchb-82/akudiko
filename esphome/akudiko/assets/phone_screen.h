#pragma once
#include "phone_enrolling.h"
#include "screens.h"

// Page "iPhone anlernen" of the settings. Only drawing.
namespace akudiko_screens {
class PhoneScreen : public Screen {
 public:
  PhoneScreen(Display &it, const Fonts &fonts, const State &state, const akudiko_phone::Session &session)
      : Screen(it, fonts, state), p_(session) {}

  void draw() {
    using akudiko_phone::Phase;
    const Phase phase = p_.phase();
    const bool over = phase >= Phase::noting || phase == Phase::choose || phase == Phase::loading;
    frame(phase == Phase::failed ? red_palette : standard_palette, "IPHONE", clock(),
          phase == Phase::finished ? "FERTIG" : p_.asks() ? "NEIN" : over ? "ZURÜCK" : "ABBRUCH");
    switch (phase) {
      case Phase::loading:
        heading("ANLERNEN");
        return words("WARTE AUF HA");
      case Phase::choose: return choose();
      case Phase::preparing:
        heading("BLUETOOTH");
        words("MOMENT");
        return draw_bar(it_, *color_, 0);
      case Phase::visible: return invite("BLUETOOTH", p_.name(), "AM IPHONE WÄHLEN");
      case Phase::pairing: return invite(p_.name(), "KOPPELN", "AM IPHONE BESTÄTIGEN");
      case Phase::saving:
        heading(p_.name());
        words("REGISTRIERE");
        return draw_bar(it_, *color_, 10);
      case Phase::ask_place: return ask("ORT ZEIGEN?", "AUF DEN AKUDIKOS");
      case Phase::ask_room: return ask("RAUM IN HA?", "MIT VERLAUF");
      case Phase::noting:
        heading(person());
        words("MOMENT");
        return draw_bar(it_, *color_, 10);
      case Phase::finished:
        heading(person());
        words("GEKOPPELT");
        draw_bar(it_, *color_, 10);
        return hint(p_.without_rank() ? "RANG IN HA ERGÄNZEN" : "BEACON REGISTRIERT");
      default:
        heading("ABGEBROCHEN");
        words(p_.problem());
        return hint("NOCHMAL: ZURÜCK");
    }
  }

 private:
  void choose() {
    using akudiko_phone::Permission;
    const auto permission = p_.persons()[p_.person()].permission;
    const bool several = p_.persons().size() > 1;
    segment_labels("", permission == Permission::given ? "START" : "");
    heading("WEM GEHÖRT ES", format("%d/%d", p_.person() + 1, int(p_.persons().size())));
    words(person());
    if (several) text(left, 160, font_.label, color_->detail, TextAlign::BASELINE_LEFT, "ANTIPPEN: ANDERE");
    hint(permission == Permission::needs_code ? "ERST CODE SAGEN" : permission == Permission::needs_beacon ? "BEACON FEHLT HIER" : "");
  }
  void ask(const char *question, const char *explanation) {
    segment_labels("", "JA");
    heading(person(), "GEKOPPELT");
    words(question);
    hint(explanation);
  }
  // The bar shows the time that is left.
  void invite(const std::string &title, const std::string &text, const std::string &advice) {
    const int seconds = p_.seconds_left(s_.now_ms);
    heading(title, format("%d:%02d", seconds / 60, seconds % 60));
    words(text);
    draw_bar(it_, *color_, (seconds + 11) / 12);
    hint(advice);
  }
  std::string person() { return upper(cut(font_.value, p_.persons()[p_.person()].name, right - left)); }
  void hint(const std::string &value) {
    text(left, 184, font_.label, color_->detail, TextAlign::BASELINE_LEFT, value);
  }

  const akudiko_phone::Session &p_;
};
}  // namespace akudiko_screens
