#pragma once
#include "learning.h"
#include "screens.h"

// Page with the learning plan of one child. Only drawing; no grades.
namespace akudiko_screens {
class LearningScreen : public Screen {
 public:
  LearningScreen(Display &it, const Fonts &fonts, const State &state, const akudiko_learning::Page &page)
      : Screen(it, fonts, state), p_(page) {}

  void draw() {
    const auto &children = p_.plan.children;
    const int count = int(children.size());
    frame(standard_palette, "MATHEMARCH", clock(), count > 1 ? format("%d/%d", p_.index() + 1, count) : "LERNEN");
    if (!s_.online || !count) {
      heading("LERNPLAN");
      return words(!s_.online ? "HA OFFLINE" : p_.plan.message.empty() ? "WARTE AUF HA" : upper(p_.plan.message));
    }
    if (count > 1) segment_labels("", "WEITER");
    const auto &child = children[p_.index()];
    if (ringed) return ring_child(child, count);
    heading(upper(child.name), "HEUTE");
    big(child.planned < 0 ? "--" : format("%d", child.planned), "MIN");
    draw_bar(it_, *color_, child.planned > 0 && child.done > 0 ? std::min(10, child.done * 10 / child.planned) : 0);
    text(left, 169, font_.label, color_->detail, TextAlign::BASELINE_LEFT, tasks(child));
    const bool exam = !child.subject.empty() && child.days >= 0;
    const std::string days = !exam ? "" : child.days == 0 ? "HEUTE" : child.days == 1 ? "MORGEN"
                                                                    : format("%d TAGE", child.days);
    const int available = right - left - width(font_.label, days) - 8;
    text(left, 187, font_.label, color_->value, TextAlign::BASELINE_LEFT,
         exam ? cut(font_.label, upper(child.subject), available) : "KEINE ARBEIT GEPLANT");
    text(right, 187, font_.label, color_->value, TextAlign::BASELINE_RIGHT, days);
  }

 private:
  // The ring shows how much of today is done.
  void ring_child(const akudiko_learning::Child &child, int count) {
    ring_ground();
    if (child.planned > 0) akudiko_ring::value(it_, 0, std::min(360.0f, child.done * 360.0f / child.planned), signal_color);
    centred(56, font_.value, color_->value, child.name);
    two_parts(116, font_.digits, child.planned < 0 ? "--" : format("%d", child.planned), "", 0);
    centred(134, font_.label, color_->detail, child.done > 0 ? format("Minuten, %d erledigt", child.done) : "Minuten heute");
    centred(158, font_.label, color_->value, tasks(child));
    if (!child.subject.empty() && child.days >= 0)
      centred(176, font_.label, color_->detail,
              child.subject + (child.days == 0 ? " heute" : child.days == 1 ? " morgen" : format(" in %d Tagen", child.days)));
    ring_pages(p_.index(), count);
  }
  static std::string tasks(const akudiko_learning::Child &child) {
    if (child.open > 0) return child.open == 1 ? "1 AUFGABE OFFEN" : format("%d AUFGABEN OFFEN", child.open);
    if (!child.next.empty()) return "NÄCHSTE EINHEIT " + child.next;
    return child.open == 0 ? "ALLES ERLEDIGT" : "";
  }

  const akudiko_learning::Page &p_;
};
}  // namespace akudiko_screens
