#pragma once
#include "climate_presets.h"
#include "screens.h"

// Page to choose a preset of the thermostat. Only drawing.
namespace akudiko_screens {
class PresetScreen : public Screen {
 public:
  using Screen::Screen;

  void draw(const std::vector<std::string> &presets, const std::string &active) {
    frame(standard_palette, "RAUMKLIMA", clock(), "ZURÜCK");
    segment_labels("", "MODUS");
    heading("VOREINSTELLUNG");
    for (size_t i = 0; i < presets.size(); ++i) {
      const Box box = akudiko_room::PresetMenu::box(i, presets.size());
      const bool chosen = presets[i] == active;
      const Color shade = chosen ? color_->primary : color_->bar_off;
      button_shape(box, shade);
      if (!chosen && !reduced) it_.filled_rectangle(box.x, box.y + 7, 5, box.height - 14, i % 3 == 1 ? color_->accent : color_->secondary);
      const std::string name = upper(akudiko_room::preset_name(presets[i]));
      Font *font = width(font_.value, name) <= box.width - 14 ? font_.value : font_.label;
      text(box.x + box.width / 2 + 1, box.y + (box.height + font->get_capheight()) / 2, font, label_on(shade) == ground && chosen ? ground : color_->value,
           TextAlign::BASELINE_CENTER, cut(font, name, box.width - (reduced ? 4 : 10)), shade);
    }
  }
};
}  // namespace akudiko_screens
