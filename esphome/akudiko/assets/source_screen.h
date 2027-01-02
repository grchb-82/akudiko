#pragma once
#include "screens.h"
#include "sources.h"

// Page of another DODENA integration, and the overview of their versions. Only drawing.
namespace akudiko_screens {
class SourceScreen : public Screen {
 public:
  using Screen::Screen;

  void draw(const akudiko_sources::Page &page, int number) {
    const int count = page.page() == number ? page.count() : 0;
    const std::string action = count ? page.action(s_.now_ms) : "";
    frame(standard_palette, akudiko_sources::titles[number - akudiko_sources::first_page], clock(),
          !action.empty() ? action : count > 1 ? format("%d/%d", page.index() + 1, count)
          : reduced && count && *page.footer(s_.now_ms) ? "" : "SYSTEM");
    if (!s_.online || !count) {
      heading("DODENA");
      const bool missing = akudiko_sources::registry.missing() & (1u << number);
      return words(!s_.online ? "HA OFFLINE" : missing ? "NICHT EINGERICHTET" : page.page() != number || page.message().empty()
                                                                                    ? "WARTE AUF HA" : upper(page.message()));
    }
    segment_labels("", page.footer(s_.now_ms));
    const auto &card = page.card();
    heading(upper(card.heading), upper(card.note));
    if (card.value.find_first_not_of("0123456789,.:-+") == std::string::npos && !card.value.empty()) big(card.value, upper(card.unit));
    else words(card.value.empty() ? "--" : cut(font_.value, upper(card.value), right - left));
    if (card.percent >= 0) draw_bar(it_, *color_, (card.percent + 5) / 10);
    // The mode that would be set replaces the lines below.
    if (const int mode = page.proposed(s_.now_ms); mode >= 0) return line(184, page.mode(mode), "", true);
    line(169, upper(card.lines[0][0]), upper(card.lines[0][1]), false);
    line(187, upper(card.lines[1][0]), upper(card.lines[1][1]), true);
  }

  void versions(const akudiko_sources::Overview &overview) {
    const auto &list = akudiko_sources::registry.list;
    frame(standard_palette, "INTEGRATIONEN", clock(), "ZURÜCK");
    if (!s_.online || list.empty()) {
      heading("DODENA");
      return words(!s_.online ? "HA OFFLINE" : "KEINE");
    }
    if (overview.pages() > 1) segment_labels("", "WEITER");
    const int begin = overview.page() * overview.rows, end = std::min(int(list.size()), begin + overview.rows);
    for (int i = begin, y = twin_angles ? 103 : 74; i < end; ++i, y += twin_angles ? 20 : 25) {
      const auto &entry = list[i];
      const std::string version = entry.working ? entry.version : "GESTÖRT";
      const Color color = entry.working ? color_->value : offline;
      const int available = right - left - width(font_.label, version) - 8;
      text(left, y, font_.label, color, TextAlign::BASELINE_LEFT, shorten(font_.label, upper(entry.name), available));
      text(right, y, font_.label, entry.working ? color_->detail : offline, TextAlign::BASELINE_RIGHT, version);
    }
  }

 private:
  void line(int y, const std::string &first, std::string second, bool stressed) {
    second = shorten(font_.label, second, 100);
    const int available = right - left - (second.empty() ? 0 : width(font_.label, second) + 8);
    text(left, y, font_.label, stressed ? color_->value : color_->detail, TextAlign::BASELINE_LEFT, shorten(font_.label, first, available));
    text(right, y, font_.label, color_->value, TextAlign::BASELINE_RIGHT, second);
  }
};
}  // namespace akudiko_screens
