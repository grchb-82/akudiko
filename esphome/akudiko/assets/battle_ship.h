#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <utility>
#include <vector>
#include "smooth.h"

// Solid bodies for the ships of the battle: corners, triangles and the simple shapes from which a ship is
// built, and how it is drawn. The ships themselves are in battle_fleet.h and battle_blueprint.h.
// A ship lies along x with its bow at the negative end; y points to the side and z upwards.
namespace akudiko_ship {
using esphome::Color;
using esphome::display::Display;

struct Point { float x, y, z; };
inline Point operator+(Point a, Point b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
inline Point operator-(Point a, Point b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
inline Point middle(Point a, Point b) { return {(a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2}; }
inline Point cross(Point a, Point b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }

enum Part : uint8_t { hull, blade, ring, engine, slab, machine, weak_spot };
struct Face { std::array<uint16_t, 3> corners; Part part; };

// One cut through a body along the direction of flight; "raised" moves its middle upwards.
struct Slice { float along, wide, high, raised; };
struct Knot { Point at; float chord, thick; };

class Body {
 public:
  std::vector<Point> points;
  std::vector<Face> faces;
  std::vector<std::array<uint16_t, 2>> edges;       // glowing edges of slabs
  float reach{1};                                   // from the middle to the farthest corner in the usual position

  void clear() {
    points.clear();
    faces.clear();
    edges.clear();
  }
  float farthest() const {
    float far = 1;
    for (const auto &p : points) far = std::max(far, std::sqrt(p.x * p.x + p.y * p.y + p.z * p.z));
    return far;
  }

  int add(Point p) {
    points.push_back(p);
    return int(points.size()) - 1;
  }
  // The front of a face looks away from "inside".
  void face(int a, int b, int c, Part part, Point inside) {
    const Point n = cross(points[b] - points[a], points[c] - points[a]), out = points[a] - inside;
    if (n.x * out.x + n.y * out.y + n.z * out.z < 0) std::swap(b, c);
    faces.push_back({{uint16_t(a), uint16_t(b), uint16_t(c)}, part});
  }
  void quad(int a, int b, int c, int d, Part part, Point inside) {
    face(a, b, c, part, inside);
    face(a, c, d, part, inside);
  }

  // Body with several cuts from the bow to the stern, moved to the side by "aside".
  void loft(const std::vector<Slice> &slices, int corners, Part part = hull, Part stern = engine, float aside = 0) {
    const int first = int(points.size());
    for (const auto &cut : slices)
      for (int i = 0; i < corners; ++i) {
        const float a = 2 * float(M_PI) * (i + 0.5f) / corners;
        add({cut.along, aside + cut.wide * std::cos(a), cut.raised + cut.high * std::sin(a)});
      }
    for (size_t k = 0; k + 1 < slices.size(); ++k)
      for (int i = 0; i < corners; ++i) {
        const int j = (i + 1) % corners, a = first + int(k) * corners, b = a + corners;
        quad(a + i, a + j, b + j, b + i, part,
             {(slices[k].along + slices[k + 1].along) / 2, aside, (slices[k].raised + slices[k + 1].raised) / 2});
      }
    const auto close = [&](const Slice &cut, int from, Part end, float inwards) {
      const int center = add({cut.along, aside, cut.raised});
      for (int i = 0; i < corners; ++i) face(center, from + i, from + (i + 1) % corners, end, {cut.along + inwards, aside, cut.raised});
    };
    close(slices.front(), first, part, 20);
    close(slices.back(), first + int(slices.size() - 1) * corners, stern, -20);
  }
  // Flat blade along a way; its chord lies in the direction of flight, "up" is across to it.
  void blade_along(const std::vector<Knot> &knots, Point up, Part part = blade) {
    int before = -1;
    Point inside{};
    for (const auto &knot : knots) {
      const int first = int(points.size());
      add({knot.at.x - knot.chord, knot.at.y, knot.at.z});
      add({knot.at.x, knot.at.y + up.y * knot.thick, knot.at.z + up.z * knot.thick});
      add({knot.at.x + knot.chord, knot.at.y, knot.at.z});
      add({knot.at.x, knot.at.y - up.y * knot.thick, knot.at.z - up.z * knot.thick});
      for (int i = 0; i < 4 && before >= 0; ++i)
        quad(before + i, first + i, first + (i + 1) % 4, before + (i + 1) % 4, part, middle(inside, knot.at));
      before = first;
      inside = knot.at;
    }
  }
  // Plate with straight edges between two places; "over" points to its upper side.
  void plate(Point a, float chord_a, Point b, float chord_b, float thick, Point over, Part part = blade, Part rim = machine) {
    const int first = int(points.size());
    for (const auto &[p, chord] : {std::pair<Point, float>{a, chord_a}, {b, chord_b}})
      for (const float up : {1.0f, -1.0f})
        for (const float along : {-1.0f, 1.0f})
          add({p.x + along * chord + over.x * thick * up, p.y + over.y * thick * up, p.z + over.z * thick * up});
    static constexpr int sides[6][4] = {{0, 1, 5, 4}, {2, 3, 7, 6}, {0, 2, 6, 4}, {1, 3, 7, 5}, {0, 1, 3, 2}, {4, 5, 7, 6}};
    for (int i = 0; i < 6; ++i)
      quad(first + sides[i][0], first + sides[i][1], first + sides[i][2], first + sides[i][3], i < 2 ? part : rim, middle(a, b));
  }
  // Straight tube in the direction of flight; an engine glows at its end.
  void tube(Point at, float half, float radius, Part end, Part part = machine) {
    loft({{at.x - half, radius * 0.8f, radius * 0.8f, at.z}, {at.x - half * 0.7f, radius, radius, at.z},
          {at.x + half, radius * 0.9f, radius * 0.9f, at.z}}, 6, part, end, at.y);
  }
};

struct Look { Color light, dark, line, engine, slab, glow, weak; };

// The same view as the cube of the location: turned around the vertical axis and seen slightly from above.
class Drawing {
 public:
  // "noise" from 0 to 1 tears the picture into lines if the lock on the target is bad; "moment" changes them.
  void draw(Display &it, const Body &body, float yaw, float roll, float cx, float cy, float scale, const Look &look, bool solid,
            float noise = 0, uint32_t moment = 0) {
    constexpr float sin_pitch = 0.47f, cos_pitch = 0.883f;
    const float cos_yaw = std::cos(yaw), sin_yaw = std::sin(yaw), cos_roll = std::cos(roll), sin_roll = std::sin(roll);
    noise_ = noise;
    moment_ = moment;
    seen_.clear();
    for (const auto &p : body.points) {
      const float across = p.x * cos_yaw - p.y * sin_yaw, depth = p.x * sin_yaw + p.y * cos_yaw;
      const float up = p.z * cos_roll - across * sin_roll, side = across * cos_roll + p.z * sin_roll;
      seen_.push_back({cx + scale * side, cy + scale * (depth * sin_pitch - up * cos_pitch), depth * cos_pitch + up * sin_pitch});
    }
    if (!solid) {
      for (const auto &face : body.faces)
        for (int i = 0; i < 3; ++i) line(it, face.corners[i], face.corners[(i + 1) % 3], look.line);
      return;
    }
    order_.clear();
    for (size_t i = 0; i < body.faces.size(); ++i) {
      const auto &corners = body.faces[i].corners;
      const Point &a = seen_[corners[0]], &b = seen_[corners[1]], &c = seen_[corners[2]];
      // In the picture y points downwards and the depth towards the viewer.
      const Point n = cross(b - a, c - a);
      const float size = std::sqrt(n.x * n.x + n.y * n.y + n.z * n.z);
      if (size < 0.01f || n.z <= 0) continue;
      const float shine = std::max(0.0f, (-0.42f * n.x - 0.66f * n.y + 0.62f * n.z) / size);
      order_.push_back({a.z + b.z + c.z, uint16_t(i), uint8_t(std::lround(255 * std::min(1.0f, shine)))});
    }
    std::sort(order_.begin(), order_.end(), [](const Entry &a, const Entry &b) { return a.depth < b.depth; });
    for (const auto &entry : order_) {
      const Face &face = body.faces[entry.face];
      fill(it, seen_[face.corners[0]], seen_[face.corners[1]], seen_[face.corners[2]], color_of(face.part, entry.shine / 255.0f, look));
      if (face.part != slab) continue;
      for (const auto &edge : body.edges)
        if (has(face, edge[0]) && has(face, edge[1])) line(it, edge[0], edge[1], look.glow);
    }
  }
  void forget() {
    std::vector<Point>().swap(seen_);
    std::vector<Entry>().swap(order_);
  }

 private:
  struct Entry { float depth; uint16_t face; uint8_t shine; };

  static Color color_of(Part part, float shine, const Look &look) {
    switch (part) {
      case engine: return look.engine;
      case weak_spot: return akudiko_smooth::mix(look.weak, look.dark, 0.55f + 0.45f * shine);
      case slab: return akudiko_smooth::mix(look.slab, look.dark, 0.1f + 0.75f * shine);
      case machine: return akudiko_smooth::mix(look.light, look.dark, 0.03f + 0.42f * shine);
      case ring: return akudiko_smooth::mix(look.light, look.dark, 0.15f + 0.6f * shine);
      default: return akudiko_smooth::mix(look.light, look.dark, 0.08f + 0.92f * shine * shine);
    }
  }
  static bool has(const Face &face, uint16_t corner) {
    return face.corners[0] == corner || face.corners[1] == corner || face.corners[2] == corner;
  }
  void line(Display &it, uint16_t from, uint16_t to, Color color) const {
    const Point &a = seen_[from], &b = seen_[to];
    const int shift = shifted(int(std::lround(a.y)));
    if (shift == lost) return;
    it.line(int(std::lround(a.x)) + shift, int(std::lround(a.y)), int(std::lround(b.x)) + shift, int(std::lround(b.y)), color);
  }
  // How far a row of the picture is torn to the side, or "lost" if it is missing.
  static constexpr int lost = 1000;
  int shifted(int y) const {
    if (noise_ <= 0) return 0;
    uint32_t dice = (uint32_t(y / 2) * 2654435761u) ^ (moment_ * 40503u);
    dice ^= dice >> 13;
    dice *= 1274126177u;
    dice ^= dice >> 16;
    const float luck = float(dice % 1000) / 1000;
    if (luck < noise_ * 0.4f) return lost;
    return luck > 1 - noise_ * 0.6f ? int((dice >> 12) % 13) - 6 : 0;
  }
  // Row by row; also safe for faces that are seen from the side.
  void fill(Display &it, const Point &a, const Point &b, const Point &c, Color color) const {
    const Point *corners[] = {&a, &b, &c};
    const int top = int(std::ceil(std::min({a.y, b.y, c.y}))), bottom = int(std::floor(std::max({a.y, b.y, c.y})));
    for (int y = top; y <= bottom; ++y) {
      float left = 1e6f, right = -1e6f;
      for (int i = 0; i < 3; ++i) {
        const Point &p = *corners[i], &q = *corners[(i + 1) % 3];
        if ((p.y > y) == (q.y > y)) continue;
        const float x = p.x + (q.x - p.x) * (y - p.y) / (q.y - p.y);
        left = std::min(left, x);
        right = std::max(right, x);
      }
      const int shift = shifted(y), from = int(std::lround(left)), to = int(std::lround(right));
      if (left <= right && shift != lost) it.filled_rectangle(from + shift, y, to - from + 1, 1, color);
    }
  }
  std::vector<Point> seen_;
  std::vector<Entry> order_;
  float noise_{0};
  uint32_t moment_{0};
};
}  // namespace akudiko_ship
