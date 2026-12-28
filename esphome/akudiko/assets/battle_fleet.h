#pragma once
#include <string>
#include "battle.h"
#include "battle_blueprint.h"

// The ships of the battle. Most of them are made by dice from the numbers of the integration, so no two of
// them look the same. Some peoples have ships of their own, and some ships were designed by the language model.
namespace akudiko_ship {

// How the four kinds differ: cuts through the hull from the bow to the stern, and the wings.
struct Style { Slice cuts[5]; float rise, sweep, chord, thick; };      // rise in degrees, sweep backwards
inline const Style &style_of(int kind) {
  static constexpr Style styles[] = {
    {{{-78, 2, 2, 0}, {-38, 11, 8, 0}, {4, 17, 13, 0}, {40, 15, 11, 0}, {58, 9, 7, 0}}, 14, 40, 1.0f, 4},      // slim, wings swept back
    {{{-74, 11, 8, 0}, {-52, 22, 16, 0}, {0, 26, 21, 0}, {48, 24, 18, 0}, {68, 16, 12, 0}}, 16, 10, 1.15f, 7}, // long and heavy
    {{{-60, 5, 4, 0}, {-34, 20, 11, 0}, {0, 29, 15, 0}, {28, 23, 14, 0}, {46, 12, 9, 0}}, -20, -34, 1.2f, 6},  // wings forwards and down
    {{{-66, 3, 2, 0}, {-26, 22, 6, 0}, {14, 34, 9, 0}, {38, 26, 8, 0}, {52, 14, 5, 0}}, 5, 52, 0.9f, 3},       // flat and wide
  };
  return styles[kind & 3];
}

// Always the same numbers for the same opponent, so that a ship keeps its form while it turns.
class Dice {
 public:
  explicit Dice(const std::string &seed) {
    for (const char c : seed) state_ = (state_ ^ uint8_t(c)) * 16777619u;
    if (!state_) state_ = 1;
  }
  float between(float low, float high) {
    state_ ^= state_ << 13;
    state_ ^= state_ >> 17;
    state_ ^= state_ << 5;
    return low + (high - low) * float(state_ % 1000) / 999.0f;
  }
  bool chance(float share) { return between(0, 1) < share; }

 private:
  uint32_t state_{2166136261u};
};

// Ship with a hull, pairs of wings, sometimes engines at the wings, a fin or a ring.
class DiceShip {
 public:
  DiceShip(Body &body, const akudiko_battle::Shape &shape, const std::string &name, const Motion &motion)
      : body_(body), shape_(shape), motion_(motion), style_(style_of(shape.kind)) {
    Dice dice(name + std::to_string(shape.length * 1000 + shape.width * 10 + shape.arms));
    // The kind gives the character, the dice give the ship.
    const float longer = dice.between(0.8f, 1.15f), wider = dice.between(0.7f, 1.3f), higher = dice.between(0.75f, 1.35f);
    for (auto &cut : style_.cuts) {
      cut.along *= longer;
      cut.wide *= wider * dice.between(0.75f, 1.3f);
      cut.high *= higher * dice.between(0.8f, 1.25f);
    }
    style_.rise += dice.between(-14, 14);
    style_.sweep += dice.between(-16, 16) + motion.sweep();
    style_.chord *= dice.between(0.65f, 1.15f);
    root_ = dice.between(-14, 26);
    pods_ = dice.chance(0.45f);
    body.loft({style_.cuts, style_.cuts + 5}, 8);
    // A pair of wings, two crossed pairs or three pairs; an odd number adds a fin.
    const int pairs = shape.arms / 2;
    for (int i = 0; i < pairs; ++i) {
      const float angle = pairs == 1 ? style_.rise : i == 0 ? style_.rise + 24 : i == 1 ? style_.rise - 34 : style_.rise - 5;
      for (const int side : {1, -1}) wing(side, angle + motion.lift(side), i == 0 ? 1.0f : i == 1 ? 0.82f : 0.6f);
    }
    if (shape.arms % 2) wing(1, 90, 0.5f);
    if (shape.ring) ring_around(shape.ring * 0.95f);
  }

 private:
  // Three rhombic cuts and a point at the end.
  void wing(int side, float degrees, float share) {
    const float angle = degrees * float(M_PI) / 180, c = std::cos(angle) * side, n = std::sin(angle);
    const float span = shape_.length * share * 0.92f, chord = (12 + shape_.width * 0.5f) * style_.chord;
    const float sweep = style_.sweep + shape_.hook * 0.7f;
    const auto place = [&](float out, float along, float up) { return Point{along, out * c - up * n * side, out * n + up * std::fabs(c)}; };
    struct Cut { float out, along, half, thick; };
    const Cut cuts[] = {{8, root_, chord * 1.35f, style_.thick}, {span * 0.5f, root_ + sweep * 0.35f, chord * 0.85f, style_.thick * 0.8f},
                        {span * 0.85f, root_ + sweep * 0.85f, chord * 0.42f, style_.thick * 0.5f}};
    int before = -1;
    Point inside{};
    for (const auto &cut : cuts) {
      const int first = int(body_.points.size());
      body_.add(place(cut.out, cut.along - cut.half, 0));
      body_.add(place(cut.out, cut.along, cut.thick));
      body_.add(place(cut.out, cut.along + cut.half, 0));
      body_.add(place(cut.out, cut.along, -cut.thick));
      const Point center = place(cut.out, cut.along, 0);
      for (int i = 0; i < 4 && before >= 0; ++i)
        body_.quad(before + i, first + i, first + (i + 1) % 4, before + (i + 1) % 4, blade, middle(inside, center));
      before = first;
      inside = center;
    }
    const int tip = body_.add(place(span, root_ + sweep * 1.2f, 0));
    for (int i = 0; i < 4; ++i) body_.face(before + i, tip, before + (i + 1) % 4, blade, inside);
    if (pods_ && share > 0.9f) {
      const float radius = 5 + style_.thick * 0.5f;
      const Point at = place(span * 0.6f, root_ + sweep * 0.45f, 0);
      body_.loft({{at.x - 24, 0.5f, 0.5f, at.z}, {at.x - 10, radius, radius, at.z}, {at.x + 20, radius, radius, at.z}}, 6, hull, engine, at.y);
    }
  }
  // Around the hull, across the direction of flight.
  void ring_around(float radius) {
    constexpr int parts = 16;
    const int first = int(body_.points.size());
    for (int i = 0; i < parts; ++i) {
      const float a = 2 * float(M_PI) * i / parts, c = std::cos(a), n = std::sin(a);
      body_.add({8, (radius + 4) * c, (radius + 4) * n});
      body_.add({18, radius * c, radius * n});
      body_.add({-2, radius * c, radius * n});
    }
    for (int i = 0; i < parts; ++i) {
      const float a = 2 * float(M_PI) * (i + 0.5f) / parts;
      const Point inside{8, (radius + 1) * std::cos(a), (radius + 1) * std::sin(a)};
      const int p = first + 3 * i, q = first + 3 * ((i + 1) % parts);
      for (int k = 0; k < 3; ++k) body_.quad(p + k, q + k, q + (k + 1) % 3, p + (k + 1) % 3, ring, inside);
    }
  }
  Body &body_;
  const akudiko_battle::Shape &shape_;
  const Motion motion_;
  Style style_;
  float root_{14};
  bool pods_{false};
};

// Cylinder (0), pyramid (1), double pyramid (2) or prism (3) made of slabs that turn against each other.
inline void solid_of_slabs(Body &body, int form, float twist) {
  constexpr int layers = 5;
  const int corners = form == 0 ? 12 : form == 3 ? 3 : 4;
  const float height = form == 0 ? 130 : form == 1 ? 105 : form == 2 ? 150 : 125;
  const auto radius = [&](float h) {
    return form == 0 ? 48.0f : form == 1 ? 78 * (1 - h) + 1 : form == 2 ? 70 * (1 - std::fabs(2 * h - 1)) + 1 : 58.0f;
  };
  for (int k = 0; k < layers; ++k) {
    const float low = (k + 0.06f) / layers, high = (k + 0.86f) / layers;
    const float turn = (k % 2 ? 1 : -1) * (0.35f + twist * 2 * float(M_PI) / corners) + (form == 3 ? k * 0.18f : 0);
    const bool split = form == 2 && k == layers / 2;                  // the widest place
    const int cuts = split ? 3 : 2;
    const float heights[] = {low, split ? 0.5f : high, high};
    const Point inside{0, 0, ((low + high) / 2 - 0.5f) * height};
    int before = -1;
    for (int cut = 0; cut < cuts; ++cut) {
      const int first = int(body.points.size());
      const float r = radius(heights[cut]), z = (heights[cut] - 0.5f) * height;
      for (int i = 0; i < corners; ++i) {
        const float a = 2 * float(M_PI) * (i + 0.5f) / corners + turn;
        body.add({r * std::cos(a), r * std::sin(a), z});
      }
      for (int i = 0; i < corners; ++i) {
        const int j = (i + 1) % corners;
        body.edges.push_back({uint16_t(first + i), uint16_t(first + j)});
        if (before < 0) continue;
        body.quad(before + i, before + j, first + j, first + i, slab, inside);
        if (corners < 8) body.edges.push_back({uint16_t(before + i), uint16_t(first + i)});
      }
      if (cut == 0 || cut == cuts - 1)
        for (int i = 1; i + 1 < corners; ++i) body.face(first, first + i, first + i + 1, slab, inside);
      before = first;
    }
  }
}

// Heavy wedge with a ram and spikes; for an attack the blades at its sides fold forwards.
inline void wedge(Body &body, const Motion &motion) {
  body.loft({{-58, 5, 9, -4}, {-30, 15, 20, -2}, {10, 24, 27, 0}, {48, 28, 30, 0}, {58, 22, 24, 0}}, 6);
  body.loft({{-112, 0.5f, 0.5f, -10}, {-80, 5, 5, -8}, {-52, 8, 9, -5}}, 4, hull, hull);
  for (int i = 0; i < 4; ++i) {
    const float x = -22 + i * 20, high = 20 + i * 7;
    body.blade_along({{{x, 0, 14.0f + i * 3}, 9, 5}, {{x + 9, 0, 22 + high}, 1, 0.6f}}, {0, 1, 0});
  }
  for (const int side : {1, -1}) {
    const float along = motion.wings > 0 ? -30 * motion.wings : -20 * motion.wings;
    const float out = 46 - 8 * std::fabs(motion.wings), low = motion.stuck(side) ? -22 : 0;
    body.blade_along({{{34, side * 20.0f, 0}, 15, 6}, {{30 + along * 0.7f, side * (out - 2), low}, 11, 5}}, {0, 0, 1});
    body.blade_along({{{22 + along * 1.6f, side * out, low + 34}, 6, 2}, {{16 + along, side * out, low + 10}, 26, 4},
                      {{16 + along, side * out, low - 10}, 26, 4}, {{22 + along * 1.6f, side * out, low - 34}, 6, 2}}, {0, 1, 0}, weak_spot);
  }
}

// Slim crescent, open to the front, with a cabin in its middle. It closes before it cloaks itself.
inline void crescent(Body &body, const Motion &motion) {
  constexpr int parts = 14;
  const float bend = 0.27f + 0.09f * motion.fold - 0.05f * motion.wings;
  int before = -1;
  Point inside{};
  for (int i = 0; i <= parts; ++i) {
    const float share = std::fabs(2.0f * i / parts - 1), fullness = 1 - share * share, a = (i - parts / 2) * bend;
    const float wide = 17 * fullness + 1, high = 8 * fullness + 0.8f, c = std::cos(a), n = std::sin(a);
    const Point center{74 * c - 30, 74 * n, 0};
    const int first = int(body.points.size());
    body.add({center.x + wide * c, center.y + wide * n, 0});
    body.add({center.x, center.y, high});
    body.add({center.x - wide * c, center.y - wide * n, 0});
    body.add({center.x, center.y, -high});
    for (int k = 0; k < 4 && before >= 0; ++k)
      body.quad(before + k, first + k, first + (k + 1) % 4, before + (k + 1) % 4, blade, middle(inside, center));
    before = first;
    inside = center;
  }
  body.loft({{18, 2, 2, 5}, {34, 9, 8, 6}, {52, 10, 9, 5}, {68, 5, 5, 3}}, 6);
  body.loft({{34, 1, 1, 16}, {40, 4, 4, 16}, {50, 3, 3, 14}}, 6, weak_spot, weak_spot);
}

// Machines with jointed wings: 0 needle probe, 1 crescent wings, 2 long boom, 3 broad shield with two lenses.
struct Wing { float x, root, span1, span2, chord1, chord2, chord3, back1, back2, thick; int slats; };
inline void jointed_wings(Body &body, const Wing &w, const Motion &motion, float shoulder, float elbow) {
  for (const int side : {1, -1}) {
    const auto direction = [&](float degrees) {
      const float a = degrees * float(M_PI) / 180;
      return std::pair<Point, Point>{{0, side * std::cos(a), std::sin(a)}, {0, -side * std::sin(a), std::cos(a)}};
    };
    const auto go = [](Point p, Point way, float far, float back) { return Point{p.x + back, p.y + way.y * far, p.z + way.z * far}; };
    const float lift = motion.lift(side);
    const auto [out1, over1] = direction(shoulder + lift);
    const auto [out2, over2] = direction(shoulder + elbow + lift * 1.6f);
    const Point hinge{w.x, side * w.root, 2}, inner = go(hinge, out1, w.thick, 0);
    const Point knee = go(hinge, out1, w.span1, w.back1 + motion.sweep() * 0.4f);
    body.tube(hinge, w.chord1 * 0.9f, w.thick * 1.5f, machine);
    body.plate(inner, w.chord1, knee, w.chord2, w.thick, over1);
    body.tube(knee, w.chord2 * 1.05f, w.thick * 1.25f, engine, weak_spot);
    // Outside single slats with slits between them
    const float wide = w.chord2 * 0.92f / w.slats;
    for (int i = 0; i < w.slats; ++i) {
      const float place = 2 * i + 1 - w.slats, shift = place * wide, fan = place * w.span2 * 0.10f;
      body.plate(go(knee, out2, w.thick, shift), wide * 0.84f,
                 go(knee, out2, w.span2 * (1 - 0.07f * i), w.back2 + motion.sweep() + shift + fan), w.chord3 / w.slats, w.thick * 0.7f, over2);
    }
  }
}
inline void winged_machine(Body &body, int form, const Motion &motion) {
  if (form == 0) {
    body.loft({{-30, 7, 7, 2}, {-22, 12, 12, 2}, {2, 13, 13, 0}, {6, 9, 9, 0}}, 6);
    body.loft({{8, 11, 11, 0}, {26, 9, 9, 0}, {34, 6, 6, 0}}, 6);
    body.tube({-42, 0, 2}, 12, 3.6f, machine);
    body.tube({-66, 0, 2}, 12, 2.2f, machine);
    body.tube({-88, 0, 2}, 10, 1.2f, engine);
    jointed_wings(body, {-6, 13, 24, 34, 9, 8, 4, 2, 10, 2.4f, 1}, motion, 6, 4);
    for (const float side : {1.0f, -1.0f}) body.plate({30, side * 5, 0}, 6, {48, side * 16, 0}, 4, 1.8f, {0, 0, 1});
  } else if (form == 1) {
    body.loft({{-58, 4, 4, 0}, {-46, 9, 8, 1}, {-26, 13, 11, 1}, {-22, 11, 9, 1}}, 6);
    body.loft({{-20, 14, 12, 1}, {8, 14, 11, 0}, {30, 9, 8, 0}}, 6);
    jointed_wings(body, {-8, 14, 34, 48, 17, 11, 3, -8, 34, 3, 1}, motion, 4, 0);
    for (const float side : {1.0f, -1.0f}) {
      body.plate({30, side * 6, 0}, 9, {62, side * 17, 0}, 9, 2.4f, {0, 0, 1});
      body.tube({80, side * 19, 0}, 17, 5, engine);
    }
  } else if (form == 2) {
    body.loft({{-20, 10, 10, 0}, {-14, 15, 13, 0}, {22, 15, 13, 0}, {30, 10, 9, 0}}, 6);
    body.tube({-33, 0, 2}, 13, 6.5f, machine);
    body.tube({-57, 0, 5}, 12, 4.6f, machine);
    body.tube({-80, 0, 8}, 12, 3.2f, machine);
    body.loft({{-116, 1.5f, 1.5f, 9}, {-104, 5, 5, 10}, {-94, 7, 7, 10}, {-90, 5, 5, 9}}, 6, hull, machine);
    jointed_wings(body, {2, 15, 40, 46, 21, 19, 9, 0, 6, 3, 3}, motion, 8, 6);
    for (const float side : {1.0f, -1.0f}) {
      body.tube({44, side * 7, -2}, 15, 4, machine);
      body.tube({76, side * 7, -4}, 15, 2.6f, engine);
    }
  } else {
    body.loft({{-46, 30, 23, 6}, {-40, 34, 27, 6}, {-32, 34, 27, 6}, {-30, 24, 20, 4}}, 8, hull, machine);
    body.loft({{-28, 25, 21, 3}, {6, 22, 18, 0}, {24, 15, 12, 0}}, 6);
    jointed_wings(body, {-4, 23, 38, 36, 24, 21, 14, 4, 8, 4, 2}, motion, 6, -4);
    for (const float side : {1.0f, -1.0f}) {
      body.loft({{-56, 9, 9, 9}, {-52, 12, 12, 9}, {-44, 12, 12, 9}}, 8, hull, hull, side * 14);
      // Glowing lens
      const int first = int(body.points.size());
      for (int i = 0; i < 8; ++i)
        body.add({-57, side * 14 + 7.5f * std::cos(i * float(M_PI) / 4), 9 + 7.5f * std::sin(i * float(M_PI) / 4)});
      for (int i = 1; i < 7; ++i) body.face(first, first + i, first + i + 1, engine, {0, side * 14, 9});
      body.plate({-36, side * 26, 28}, 5, {-32, side * 33, 46}, 3, 2.6f, {0, 1, 0}, machine);
      body.tube({34, side * 9, 5}, 11, 5, engine);
      body.tube({34, side * 9, -7}, 11, 5, engine);
    }
  }
}

// The ship of the present opponent; it is built again only while something at it moves.
class Hangar {
 public:
  std::string blueprint;                 // set by the integration before a mission with such a ship

  const Body &ship(const akudiko_battle::Game &game, const Motion &motion) {
    const auto &s = game.shape;
    std::string key = game.name + (s.drawing == akudiko_battle::blueprint_drawing ? blueprint : "");
    for (const int value : {s.drawing, s.kind, s.arms, s.length, s.width, s.hook, s.ring, s.turn}) key += "," + std::to_string(value);
    if (key != key_ || body_.points.empty()) {
      build(game, {});                   // its size counts in the usual position
      body_.reach = body_.farthest();
      if (!(motion == Motion{})) build(game, motion);
    } else if (!(motion == motion_)) {
      build(game, motion);
    }
    key_ = key;
    motion_ = motion;
    return body_;
  }
  void forget() {
    body_ = Body{};
    key_.clear();
  }

 private:
  void build(const akudiko_battle::Game &game, const Motion &motion) {
    const int drawing = game.shape.drawing;
    body_.clear();
    if (drawing >= 1 && drawing <= 4) solid_of_slabs(body_, drawing - 1, motion.twist);
    else if (drawing == 5) wedge(body_, motion);
    else if (drawing == 6) crescent(body_, motion);
    else if (drawing >= 7 && drawing <= 10) winged_machine(body_, drawing - 7, motion);
    else if (drawing != akudiko_battle::blueprint_drawing || !build_blueprint(body_, blueprint, motion))
      DiceShip(body_, game.shape, game.name, motion);
  }
  Body body_;
  std::string key_;
  Motion motion_;
};
}  // namespace akudiko_ship
