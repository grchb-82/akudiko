#pragma once
#include <string>
#include "battle_ship.h"

// Ships that the language model has designed. The integration has checked and packed them: eight signs from
// 0-9 and a-z for every part, see battle_blueprint.py: form, x, y, z, length, width, height, marks.
namespace akudiko_ship {

// How the movable parts of a ship stand.
struct Motion {
  float wings{0};              // -1 folded back for the retreat, 0 usual, 1 forwards and down for an attack
  float fold{0};               // 1 closed before the ship cloaks itself
  float twist{0};              // slabs that turn while the ship gets used to a weapon
  bool damaged{false};         // one wing hangs down
  bool operator==(const Motion &other) const {
    return wings == other.wings && fold == other.fold && twist == other.twist && damaged == other.damaged;
  }
  bool stuck(int side) const { return damaged && side < 0; }
  // Movement of a wing in degrees, and of its end along the ship
  float lift(int side) const { return stuck(side) ? -34 : wings > 0 ? -25 * wings : -8 * wings; }
  float sweep() const { return wings > 0 ? -16 * wings : -34 * wings; }
};

namespace blueprint {
constexpr size_t signs = 8, most_parts = 20;
enum Form { body, box, tube, wing, spike, disc, dome, forms };
enum Mark { pair = 1, weak = 2, engine = 4 };

inline int value_of(char sign) {
  return sign >= '0' && sign <= '9' ? sign - '0' : sign >= 'a' && sign <= 'z' ? sign - 'a' + 10 : -1;
}
}  // namespace blueprint

// False if the text is no blueprint; then the body stays as it was.
inline bool build_blueprint(Body &ship, const std::string &text, const Motion &motion) {
  namespace plan = blueprint;
  if (text.empty() || text.size() % plan::signs || text.size() > plan::signs * plan::most_parts) return false;
  for (size_t i = 0; i < text.size(); ++i)
    if (plan::value_of(text[i]) < 0 || (i % plan::signs == 0 && plan::value_of(text[i]) >= plan::forms)) return false;
  for (size_t i = 0; i < text.size(); i += plan::signs) {
    const auto place = [&](int at) { return -100 + 200 * plan::value_of(text[i + at]) / 35.0f; };
    const auto size = [&](int at) { return 3 + 97 * plan::value_of(text[i + at]) / 35.0f; };
    const int form = plan::value_of(text[i]), marks = plan::value_of(text[i + 7]);
    const float x = place(1), y = place(2), z = place(3), half = size(4) / 2, wide = size(5) / 2, high = size(6) / 2;
    const Part part = marks & plan::weak ? weak_spot : form == plan::wing ? blade : form == plan::tube ? machine : hull;
    const Part end = marks & plan::engine ? engine : part;
    const int corners = marks & plan::pair ? 6 : 8;
    for (const int side : {1, -1}) {
      if (side < 0 && !(marks & plan::pair)) break;
      const float across = side * y;
      switch (form) {
        case plan::body:
          ship.loft({{x - half, wide * 0.25f, high * 0.25f, z}, {x - half * 0.55f, wide * 0.8f, high * 0.8f, z}, {x + half * 0.1f, wide, high, z},
                     {x + half * 0.7f, wide * 0.85f, high * 0.85f, z}, {x + half, wide * 0.6f, high * 0.6f, z}}, corners, part, end, across);
          break;
        case plan::box:
          // The four corners lie on the diagonals.
          ship.loft({{x - half, wide * 1.414f, high * 1.414f, z}, {x + half, wide * 1.414f, high * 1.414f, z}}, 4, part, end, across);
          break;
        case plan::tube:
          ship.tube({x, across, z}, half, std::min(wide, high), end, part);
          break;
        case plan::wing: {
          const float a = motion.lift(side) * float(M_PI) / 180, span = wide * 2;
          const Point over{0, -side * std::sin(a), std::cos(a)};
          ship.plate({x, across, z}, half, {x + half * 0.5f + motion.sweep(), across + side * span * std::cos(a), z + span * std::sin(a)},
                     half * 0.45f, std::max(1.5f, high * 0.6f), over, part);
          break;
        }
        case plan::spike:
          ship.loft({{x - half, 0.5f, 0.5f, z}, {x + half, wide, high, z}}, 5, part, end, across);
          break;
        case plan::disc:
          // Lying flat: its width counts across, its length along the ship
          ship.loft({{x - half, wide * 0.38f, high * 0.7f, z}, {x - half * 0.7f, wide * 0.8f, high, z}, {x, wide, high, z},
                     {x + half * 0.7f, wide * 0.8f, high, z}, {x + half, wide * 0.38f, high * 0.7f, z}}, 6, part, end, across);
          break;
        default:
          ship.loft({{x - half, wide * 0.3f, high * 0.3f, z}, {x - half * 0.5f, wide * 0.9f, high * 0.9f, z},
                     {x + half * 0.5f, wide * 0.9f, high * 0.9f, z},
                     {x + half, wide * 0.3f, high * 0.3f, z}}, corners, part, end, across);
      }
    }
  }
  return true;
}
}  // namespace akudiko_ship
