#pragma once
#include "screens.h"
#include "warnings.h"

// Page with official warnings. Only drawing.
namespace akudiko_screens {
class WarningsScreen : public Screen {
 public:
  WarningsScreen(Display &it, const Fonts &fonts, const State &state, const akudiko_warnings::Page &page)
      : Screen(it, fonts, state), p_(page) {}

  void draw() {
    const auto &warnings = p_.warnings;
    const bool ready = s_.online && warnings.valid;
    if (!ready || warnings.list.empty()) {
      frame(standard_palette, "WARNUNG", clock(), "NINA");
      heading("WARNUNGEN");
      return words(!s_.online ? "HA OFFLINE" : ready ? "KEINE" : warnings.message.empty() ? "WARTE AUF HA"
                                                                                       : upper(warnings.message));
    }
    const auto &warning = warnings.list[p_.index];
    using akudiko_warnings::Severity;
    const Severity severity = warning.severity;
    const Palette &color = severity <= Severity::severe ? red_palette
                           : severity == Severity::moderate ? yellow_palette : standard_palette;
    const int shown = int(warnings.list.size());
    if (reduced && !akudiko_skin::is_night && severity <= Severity::moderate) akudiko_skin::fill_with(akudiko_skin::yellow);
    frame(reduced ? standard_palette : color, "WARNUNG", shown > 1 ? format("%d/%d", int(p_.index) + 1, warnings.total) : clock(),
          p_.popup ? "OK" : "NINA");
    if (shown > 1) segment_labels("", "WEITER");
    static constexpr const char *levels[] = {"EXTREM", "SCHWER", "MITTEL", "GERING", "WARNUNG"};
    heading(levels[static_cast<int>(severity)], warning.until.empty() ? "" : "BIS " + warning.until);
    int y = 97;
    for (const auto &line : wrap(font_.value, upper(warning.headline), right + 6 - left, 3)) {
      text(left, y, font_.value, color_->value, TextAlign::BASELINE_LEFT, line);
      y += 25;
    }
    text(left, 184, font_.label, color_->detail, TextAlign::BASELINE_LEFT, cut(font_.label, upper(warning.sender), right - left));
  }

 private:
  // Breaks a text into lines; words that are too long are divided.
  std::vector<std::string> wrap(Font *font, const std::string &value, int available, size_t lines) {
    std::vector<std::string> result;
    std::string line;
    for (std::string word : akudiko_location::split(value, ' ')) {
      if (word.empty()) continue;
      const std::string joined = line.empty() ? word : line + " " + word;
      if (width(font, joined) <= available) {
        line = joined;
        continue;
      }
      if (!line.empty()) result.push_back(line);
      while (width(font, word) > available) {
        const std::string part = cut(font, word, available - width(font, "-"));
        result.push_back(part + "-");
        word = word.substr(part.size());
      }
      line = word;
    }
    if (!line.empty()) result.push_back(line);
    if (result.size() > lines) {
      result.resize(lines);
      result.back() = cut(font, result.back(), available - width(font, "...")) + "...";
    }
    return result;
  }

  const akudiko_warnings::Page &p_;
};
}  // namespace akudiko_screens
