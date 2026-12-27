#pragma once
#include "filter_comparison.h"
#include "screens.h"

// Page "Filtertest" of the settings. Only drawing.
namespace akudiko_screens {
// Rows of the result, one for each level of the noise filter.
constexpr int filter_row_top = 78, filter_row_height = 28;
inline int filter_level_at(int x, int y) {
  constexpr Box rows{54, filter_row_top, 160, akudiko_comparison::level_count * filter_row_height};
  return rows.contains(x, y) ? (y - rows.y) / filter_row_height : -1;
}

class FilterComparisonScreen : public Screen {
 public:
  FilterComparisonScreen(Display &it, const Fonts &fonts, const State &state,
                         const akudiko_comparison::Session &session, int current)
      : Screen(it, fonts, state), p_(session), current_(current) {}

  void draw() {
    using akudiko_comparison::Phase;
    const bool idle = p_.phase() == Phase::ready || p_.phase() == Phase::finished || p_.phase() == Phase::failed;
    frame(p_.phase() == Phase::failed ? red_palette : standard_palette, "FILTERTEST", clock(), idle ? "ZURÜCK" : "ENDE");
    switch (p_.phase()) {
      case Phase::ready:
        segment_labels("", "START");
        heading("RAUSCHFILTER");
        words("5 SÄTZE");
        return hint("MIT GERÄUSCH TESTEN");
      case Phase::loading:
        heading("RAUSCHFILTER");
        return words("WARTE AUF HA");
      case Phase::failed:
        heading("ABGEBROCHEN");
        return words(p_.problem());
      case Phase::waiting:
        heading("VERGLEICH", note(p_.compared()));
        words("WERTE AUS");
        return draw_bar(it_, *color_, p_.compared(), p_.sentence_count());
      case Phase::finished: return result();
      case Phase::rejected:
        heading("NOCHMAL", note(p_.number() + 1));
        words(p_.verdict());
        return hint(upper(p_.sentence()));
      default: return prompt(p_.phase() == Phase::listen);
    }
  }

 private:
  void hint(const std::string &value) {
    text(left, 184, font_.label, color_->detail, TextAlign::BASELINE_LEFT, value);
  }
  std::string note(int number) const { return format("%d/%d", number, p_.sentence_count()); }

  // Recognisable from a distance: the large field is filled while the device listens.
  void prompt(bool listening) {
    const Color color = listening ? offline : color_->bar_off;
    heading(listening ? "JETZT SPRECHEN" : "GLEICH SPRECHEN", note(p_.number() + 1));
    const Box field{left, 84, right - left, 48};
    button_shape(field, color);
    const std::string sentence = upper(p_.sentence());
    const size_t gap = sentence.find(' ', sentence.size() / 2 - 1);
    const auto line = [&](int y, const std::string &value) {
      text(field.x + field.width / 2, field.y + y, font_.value, listening ? ground : color_->detail,
           TextAlign::BASELINE_CENTER, value, color);
    };
    if (width(font_.value, sentence) <= field.width - 12 || gap == std::string::npos) {
      line(32, cut(font_.value, sentence, field.width - 12));
    } else {
      line(21, sentence.substr(0, gap));
      line(42, sentence.substr(gap + 1));
    }
    draw_bar(it_, *color_, p_.number() + 1, p_.sentence_count());
    if (!listening) hint("WARTE AUF ROT");
  }

  // One row of blocks for each level. The name is a button that plays a sentence. It is bright
  // for the level in use, and red for the one being played.
  void result() {
    const auto &playback = p_.playback;
    const int better = p_.suggestion(current_);
    segment_labels("NEU", better != current_ ? "ÄNDERN" : "");
    if (playback.active()) heading(playback.sounding() ? "WIEDERGABE" : "LADE", note(playback.number() + 1));
    else heading("ERKANNT", format("VON %d", p_.sentence_count()));
    constexpr int blocks = 112, space = 3;
    const int block = (right - blocks - 14 + space) / p_.sentence_count() - space;
    for (int level = 0; level < akudiko_comparison::level_count; ++level) {
      const int y = filter_row_top + 4 + level * filter_row_height;
      const Color color = level == better ? color_->accent : color_->secondary;
      const Color name = playback.active() ? (level == playback.level() ? offline : color_->label)
                         : level == current_ ? color_->value : color_->label;
      const Box button{left, y - 2, 46, 20};
      button.draw(it_, name);
      text(button.x + button.width / 2, y + 14, font_.label, ground, TextAlign::BASELINE_CENTER,
           akudiko_comparison::levels[level], name);
      for (int i = 0; i < p_.sentence_count(); ++i)
        it_.filled_rectangle(blocks + i * (block + space), y, block, 16, i < p_.hits(level) ? color : color_->bar_off);
      text(right, y + 14, font_.value, color_->value, TextAlign::BASELINE_RIGHT, std::to_string(p_.hits(level)));
    }
    if (playback.active()) return hint(upper(p_.sentence(playback.number())));
    if (*playback.problem()) return hint(playback.problem());
    text(left, 172, font_.label, color_->detail, TextAlign::BASELINE_LEFT,
         std::string(better != current_ ? "BESSER: " : "PASST: ") + akudiko_comparison::levels[better]);
    text(left, 189, font_.label, color_->label, TextAlign::BASELINE_LEFT, "STUFE ANTIPPEN: HÖREN");
  }

  const akudiko_comparison::Session &p_;
  const int current_;
};
}  // namespace akudiko_screens
