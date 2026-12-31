#pragma once
#include <cmath>
#include "location.h"
#include "screens.h"

// Views of the location page: rotating cube, the same around the beacon and its
// anchors, deck list, map of one deck and zoom on the beacon. Only drawing; navigation is in location.h.
namespace akudiko_screens {
using akudiko_location::Fix;
using akudiko_location::Level;

struct Pixel { int x, y; };

class LocationScreen : public Screen {
 public:
  LocationScreen(Display &it, const Fonts &fonts, const State &state, const akudiko_location::Page &page, bool cube)
      : Screen(it, fonts, state), page_(page), plan_(page.plan), pos_(page.position), cube_(cube) {}

  void draw() {
    if (!s_.online || !pos_.message.empty() || pos_.label.empty()) return unavailable();
    switch (page_.level) {
      case Level::near: return near();
      case Level::map: return map();
      case Level::zoom: return zoom();
      default: return cube_ ? cube() : list();
    }
  }

 private:
  const Color plane{reduced ? inactive : shades.plane}, net{reduced ? inactive : shades.net};
  const Color edge{reduced ? purple : shades.edge}, front{reduced ? blue : shades.front};
  const Color muted{reduced ? blue : shades.muted};

  // ---- Common parts -------------------------------------------------------------
  void location_frame(const std::string &side, const std::string &action) {
    const std::string heard = format("%d/%d", pos_.heard, pos_.total);
    frame(standard_palette, "ORTUNG", clock(), action, heard.c_str(), pos_.heard > 0);
    segment_labels(side.c_str(), pos_.count > 1 ? format("ZIEL %d/%d", pos_.index, pos_.count).c_str() : "");
  }
  void unavailable() {
    location_frame("-", "");
    heading("ORTUNG");
    words(!s_.online ? "HA OFFLINE" : pos_.message.empty() ? "WARTE AUF HA" : upper(pos_.message));
  }
  std::string deck_name(int index) const {
    return index < 0 ? "DECK ?" : format("DECK %d", index + akudiko_location::lowest_deck);
  }
  // Without a frame the number is enough; a disc marks the deck.
  void plain_deck(int x, int y, int index, bool active, bool marked) {
    if (marked) disc(x, y, 9, color_->value);
    text(x, y + 5, font_.label, marked ? ground : active ? color_->value : muted, TextAlign::BASELINE_CENTER,
         std::to_string(index + akudiko_location::lowest_deck), marked ? color_->value : ground);
  }
  std::string age() const {
    const unsigned seconds = pos_.age + (s_.now_ms - page_.received_ms) / 1000U;
    if (seconds < 120) return format("VOR %u S", seconds);
    // The integration sends at most 9999 seconds.
    return seconds < 7200 ? format("VOR %u MIN", (seconds + 30) / 60) : "VOR > 2 STD";
  }
  void location_heading() { heading(upper(pos_.label), pos_.heard || pos_.remembered() ? age() : ""); }
  // The chosen deck is not the deck of the beacon.
  bool elsewhere() const { return page_.deck >= 0 && !(pos_.heard && page_.deck == pos_.deck); }
  void place() {
    if (elsewhere()) return row(deck_name(page_.deck), pos_.heard ? "ZIEL " + deck_name(pos_.deck) : "KEIN EMPFANG");
    if (pos_.remembered()) return row("ZULETZT " + (pos_.room.empty() ? deck_name(pos_.deck) : upper(pos_.room)));
    if (!pos_.heard) return row("KEIN EMPFANG");
    row(pos_.room.empty() ? deck_name(pos_.deck) : deck_name(pos_.deck) + " " + upper(pos_.room));
  }
  void star(Pixel p, Color color, bool filled, int size = 5) {
    const int waist = 1;
    const Pixel tips[] = {{p.x, p.y - size}, {p.x + size, p.y}, {p.x, p.y + size}, {p.x - size, p.y}};
    const Pixel inner[] = {{p.x + waist, p.y - waist}, {p.x + waist, p.y + waist},
                           {p.x - waist, p.y + waist}, {p.x - waist, p.y - waist}};
    for (int i = 0; i < 4; ++i) {
      const Pixel &tip = tips[i], &a = inner[(i + 3) % 4], &b = inner[i];
      if (filled) it_.filled_triangle(tip.x, tip.y, a.x, a.y, b.x, b.y, color);
      it_.line(tip.x, tip.y, a.x, a.y, color);
      it_.line(tip.x, tip.y, b.x, b.y, color);
    }
    if (filled) it_.filled_rectangle(p.x - waist, p.y - waist, 2 * waist + 1, 2 * waist + 1, color);
  }
  // A measured position is a target with a white centre; a position derived
  // from the nearest pod is only a ring.
  void target(Pixel p, int radius) {
    const Color mark = reduced ? signal_color : color_->primary;
    it_.circle(p.x, p.y, radius, mark);
    it_.circle(p.x, p.y, radius - 1, mark);
    if (pos_.fix == Fix::measured) it_.filled_circle(p.x, p.y, 2, white);
  }
  // Name of the beacon or its person above the target.
  void name_tag(Pixel p) {
    constexpr int height = 17, lowest_x = 58, highest_x = 180;
    const std::string name = cut(font_.label, upper(pos_.label), 70);
    const int wide = width(font_.label, name) + 8;
    const int x = std::max(lowest_x, std::min(highest_x - wide, p.x - wide / 2));
    const int y = std::max(75, p.y - 10 - height);
    it_.filled_rectangle(x, y, wide, height, color_->primary);
    text(x + 4, y + 14, font_.label, ground, TextAlign::BASELINE_LEFT, name, color_->primary);
  }
  bool received(size_t anchor) const { return page_.consistent() && std::isfinite(pos_.ranges[anchor]); }

  // ---- Rotating cube ---------------------------------------------------------------
  // The part of the house that is drawn, 0..1 in every direction, z upwards, and its size in pixels.
  struct Space {
    float x, y, z, width, depth, height;
    int centre_x, centre_y;
    float pixels_x, pixels_y, pixels_z;
  };
  // Seen slightly from above, so that the floors stay apart.
  static constexpr float sin_pitch = 0.30f, cos_pitch = 0.95f;
  Pixel project(float x, float y, float z) const {
    const float u = ((x - space_.x) / space_.width - 0.5f) * space_.pixels_x, v = ((y - space_.y) / space_.depth - 0.5f) * space_.pixels_y;
    const float w = ((z - space_.z) / space_.height - 0.5f) * space_.pixels_z;
    const float across = u * cos_yaw_ - v * sin_yaw_, depth = u * sin_yaw_ + v * cos_yaw_;
    return {space_.centre_x + int(std::lround(across)), space_.centre_y + int(std::lround(depth * sin_pitch - w * cos_pitch))};
  }
  void look_from(float yaw) {
    cos_yaw_ = std::cos(yaw);
    sin_yaw_ = std::sin(yaw);
    // The walls facing away from the viewer
    wall_x_ = space_.x + (sin_yaw_ > 0 ? 0 : space_.width);
    wall_y_ = space_.y + (cos_yaw_ > 0 ? 0 : space_.depth);
    near_x_ = 2 * space_.x + space_.width - wall_x_;
    near_y_ = 2 * space_.y + space_.depth - wall_y_;
  }
  struct Vertex { float x, y, z; };
  void edge_line(Vertex a, Vertex b, Color color) {
    const Pixel p = project(a.x, a.y, a.z), q = project(b.x, b.y, b.z);
    it_.line(p.x, p.y, q.x, q.y, color);
  }
  void dashed(Vertex a, Vertex b, Color color) {
    const Pixel p = project(a.x, a.y, a.z), q = project(b.x, b.y, b.z);
    const int steps = std::max(1, std::max(std::abs(q.x - p.x), std::abs(q.y - p.y)));
    for (int i = 0; i <= steps; ++i)
      if (i % 4 < 2) it_.draw_pixel_at(p.x + (q.x - p.x) * i / steps, p.y + (q.y - p.y) * i / steps, color);
    it_.filled_rectangle(q.x - 1, q.y - 1, 3, 3, color);
  }
  // A floor: dark at the back, and with a double line at the front like a thin slab.
  void floor(float z, Color back, Color front) {
    edge_line({wall_x_, near_y_, z}, {wall_x_, wall_y_, z}, back);
    edge_line({wall_x_, wall_y_, z}, {near_x_, wall_y_, z}, back);
    const Pixel a = project(wall_x_, near_y_, z), b = project(near_x_, near_y_, z), c = project(near_x_, wall_y_, z);
    for (int i = 0; i < 2; ++i) {
      it_.line(a.x, a.y + i, b.x, b.y + i, front);
      it_.line(b.x, b.y + i, c.x, c.y + i, front);
    }
  }
  void fill_floor(float z) {
    const Pixel a = project(wall_x_, wall_y_, z), b = project(near_x_, wall_y_, z), c = project(near_x_, near_y_, z),
                d = project(wall_x_, near_y_, z);
    it_.filled_triangle(a.x, a.y, b.x, b.y, c.x, c.y, plane);
    it_.filled_triangle(a.x, a.y, c.x, c.y, d.x, d.y, plane);
  }
  // All floors from the lowest to the highest, that of the beacon filled.
  void floors(int first, int last, bool known) {
    for (int i = first; i <= last; ++i) {
      const float z = float(i) / akudiko_location::decks;
      const bool here = known && i == pos_.deck;
      if (here) fill_floor(z);
      floor(z, here ? color_->primary : net, here ? color_->primary : front);
    }
  }
  void uprights(float top, Color back, Color side) {
    edge_line({wall_x_, wall_y_, space_.z}, {wall_x_, wall_y_, top}, back);
    edge_line({near_x_, wall_y_, space_.z}, {near_x_, wall_y_, top}, side);
    edge_line({wall_x_, near_y_, space_.z}, {wall_x_, near_y_, top}, side);
  }
  void cube() {
    location_frame("LISTE", "KARTE");
    const bool known = pos_.heard && pos_.deck >= 0;
    // The name is at the target; only without one it stands above.
    heading(known && pos_.fix != Fix::none ? "" : upper(pos_.label), pos_.heard || pos_.remembered() ? age() : "");
    constexpr int decks = akudiko_location::decks;
    space_ = {0, 0, 0, 1, 1, 1, 116, twin_angles ? 121 : 116, 62, 62, twin_angles ? 68.0f : 74.0f};
    look_from(page_.yaw);
    uprights(1, net, edge);
    floors(0, decks - 1, known);
    // The roof only closes the house.
    edge_line({wall_x_, near_y_, 1}, {wall_x_, wall_y_, 1}, net);
    edge_line({wall_x_, wall_y_, 1}, {near_x_, wall_y_, 1}, net);
    edge_line({wall_x_, near_y_, 1}, {near_x_, near_y_, 1}, edge);
    edge_line({near_x_, near_y_, 1}, {near_x_, wall_y_, 1}, edge);
    for (size_t i = 0; i < plan_.anchors.size(); ++i) {
      const auto &anchor = plan_.anchors[i];
      if (!anchor.placed || anchor.deck < 0) continue;
      const Vertex at = middle(anchor.x, anchor.y, anchor.deck);
      if (known && received(i) && anchor.deck == pos_.deck && pos_.fix == Fix::measured)
        edge_line(middle(pos_.x, pos_.y, pos_.deck), at, color_->accent);
      star(project(at.x, at.y, at.z), received(i) ? color_->value : muted, received(i), 4);
    }
    edge_line({near_x_, near_y_, 0}, {near_x_, near_y_, 1}, edge);
    if (known && pos_.fix != Fix::none) {
      const Vertex here = middle(pos_.x, pos_.y, pos_.deck);
      dashed(here, {here.x, here.y, float(pos_.deck) / decks}, color_->primary);
      const Pixel at = project(here.x, here.y, here.z);
      target(at, 7);
      name_tag(at);
    }
    for (int i = 0; i < decks; ++i) {
      const int y = 87 + (decks - 1 - i) * 18;
      const bool active = known && i == pos_.deck;
      if (reduced) {
        plain_deck(208, y - 5, i, active, active);
        continue;
      }
      if (active) it_.filled_rectangle(183, y - 14, 42, 17, color_->value);
      text(187, y, font_.label, active ? ground : muted, TextAlign::BASELINE_LEFT, deck_name(i),
           active ? color_->value : ground);
    }
    place();
  }
  // Height of a beacon or an anchor: between two floors.
  static Vertex middle(float x, float y, int deck) { return {x, y, (deck + 0.5f) / akudiko_location::decks}; }

  // ---- Cube around the beacon and the anchors that receive it ------------------------
  void near() {
    location_frame("", "ZURÜCK");
    if (!page_.placed()) {
      location_heading();
      return place();
    }
    heading("", age());
    // Just as much of the house as they need. The decks are flatter than in reality, which leaves more for the rooms.
    constexpr int decks = akudiko_location::decks;
    constexpr float margin = 0.8f, smallest = 4.0f, deck_height = 2.2f;      // metres
    float left = pos_.x, right = pos_.x, lower = pos_.y, higher = pos_.y;
    int first = pos_.deck, last = pos_.deck;
    for (size_t i = 0; i < plan_.anchors.size(); ++i) {
      if (!takes_part(i)) continue;
      const auto &anchor = plan_.anchors[i];
      left = std::min(left, anchor.x), right = std::max(right, anchor.x);
      lower = std::min(lower, anchor.y), higher = std::max(higher, anchor.y);
      first = std::min(first, anchor.deck), last = std::max(last, anchor.deck);
    }
    const float width = std::max(smallest, (right - left) * plan_.width + 2 * margin) / plan_.width;
    const float depth = std::max(smallest, (higher - lower) * plan_.depth + 2 * margin) / plan_.depth;
    const float metres_x = width * plan_.width, metres_y = depth * plan_.depth, metres_z = (last - first + 1) * deck_height;
    // It has to fit however it is turned.
    const float across = std::hypot(metres_x, metres_y);
    constexpr float space_x = 150;
    const float space_y = twin_angles ? 84 : 90;
    const float scale = std::min(space_x / across, space_y / (across * sin_pitch + metres_z * cos_pitch));
    space_ = {(left + right - width) / 2, (lower + higher - depth) / 2, float(first) / decks, width, depth, float(last - first + 1) / decks,
              137, twin_angles ? 121 : 115, metres_x * scale, metres_y * scale, metres_z * scale};
    look_from(page_.yaw);
    uprights(space_.z + space_.height, net, edge);
    floors(first, last, true);
    std::vector<Box> occupied;
    const Vertex here = middle(pos_.x, pos_.y, pos_.deck);
    const Pixel at = project(here.x, here.y, here.z);
    occupied.push_back({at.x - 10, at.y - 10, 20, 20});
    for (size_t i = 0; i < plan_.anchors.size(); ++i) {
      if (!takes_part(i)) continue;
      const Vertex anchor = middle(plan_.anchors[i].x, plan_.anchors[i].y, plan_.anchors[i].deck);
      const Pixel place = project(anchor.x, anchor.y, anchor.z);
      dashed(here, anchor, color_->accent);
      star(place, color_->value, true);
      occupied.push_back({place.x - 5, place.y - 5, 10, 10});
    }
    edge_line({near_x_, near_y_, space_.z}, {near_x_, near_y_, space_.z + space_.height}, edge);
    dashed(here, {here.x, here.y, float(pos_.deck) / decks}, color_->primary);
    target(at, 8);
    // The floors carry their number at the corner that is farthest to the left.
    for (int i = first; i <= last; ++i) {
      Pixel corner{size, 0};
      for (const auto &end : {project(wall_x_, near_y_, float(i) / decks), project(near_x_, wall_y_, float(i) / decks)})
        if (end.x < corner.x) corner = end;
      const std::string number = std::to_string(i + akudiko_location::lowest_deck);
      text(corner.x - 5, corner.y + 1, font_.label, i == pos_.deck ? color_->primary : muted, TextAlign::BASELINE_RIGHT, number);
      occupied.push_back({corner.x - 5 - width_of(number), corner.y - 14, width_of(number), 15});
    }
    for (size_t i = 0; i < plan_.anchors.size(); ++i) {
      if (!takes_part(i)) continue;
      const Vertex anchor = middle(plan_.anchors[i].x, plan_.anchors[i].y, plan_.anchors[i].deck);
      zoom_label(project(anchor.x, anchor.y, anchor.z), plan_.anchors[i].code, occupied);
    }
    place();
  }
  // Anchors that receive the beacon and have a place in the house
  bool takes_part(size_t anchor) const {
    return received(anchor) && plan_.anchors[anchor].placed && plan_.anchors[anchor].deck >= 0;
  }
  int width_of(const std::string &value) { return width(font_.label, value); }

  // ---- Deck list ---------------------------------------------------------------------
  void list() {
    location_frame("3D", "KARTE");
    location_heading();
    if (twin_angles) return rows();
    constexpr int decks = akudiko_location::decks;
    for (int i = 0; i < decks; ++i) {
      const int y = 76 + (decks - 1 - i) * 18;
      const bool active = pos_.heard && i == pos_.deck;
      const Color line = active ? color_->primary : edge;
      if (active) {
        it_.filled_triangle(80, y, 156, y, 138, y + 13, plane);
        it_.filled_triangle(80, y, 138, y + 13, 62, y + 13, plane);
      }
      it_.line(80, y, 156, y, line);
      it_.line(156, y, 138, y + 13, line);
      it_.line(138, y + 13, 62, y + 13, line);
      it_.line(62, y + 13, 80, y, line);
      auto on_plane = [y](float x, float north) {
        return Pixel{62 + int(std::lround(x * 76 + north * 18)), y + 13 - int(std::lround(north * 13))};
      };
      for (size_t a = 0; a < plan_.anchors.size(); ++a) {
        const auto &anchor = plan_.anchors[a];
        if (!anchor.placed || anchor.deck != i) continue;
        // Keep the symbols inside the narrow plane.
        star(on_plane(0.1f + anchor.x * 0.8f, 0.25f + anchor.y * 0.5f), received(a) ? color_->value : muted, received(a), 4);
      }
      if (active && pos_.fix != Fix::none) target(on_plane(0.1f + pos_.x * 0.8f, 0.25f + pos_.y * 0.5f), 5);
      const bool chosen = i == page_.deck;
      if (reduced) {
        plain_deck(178, y + 8, i, active, chosen);
      } else {
        if (chosen) it_.filled_rectangle(158, y - 1, 43, 17, color_->value);
        text(161, y + 13, font_.label, chosen ? ground : active ? color_->value : muted, TextAlign::BASELINE_LEFT,
             deck_name(i), chosen ? color_->value : ground);
      }
      for (int bar = 0; bar < 5; ++bar)
        it_.filled_rectangle(204 + bar * 5, y + 3, 4, 9,
                             bar < pos_.levels[i] ? (active ? color_->bar : color_->accent) : color_->bar_off);
    }
    place();
  }

  // With two angles: one row for each deck; the one of the beacon or the chosen one is marked.
  void rows() {
    constexpr int decks = akudiko_location::decks, height = 22, bars = 184;
    for (int i = 0; i < decks; ++i) {
      const int y = 75 + (decks - 1 - i) * height;
      const bool here = i == pos_.deck && (pos_.heard || pos_.remembered()), marked = i == page_.shown_deck();
      const Color back = marked ? shades.marked : ground, color = marked ? white : pos_.levels[i] || here ? color_->detail : shades.past;
      if (marked) akudiko_smooth::box(it_, 63, y, 163, height - 1, 3, back, ground);
      akudiko_smooth::disc(it_, 56, y + 10, here ? 4 : 2.5f, here ? white : shades.past, ground);
      const bool named = here && !pos_.room.empty();
      const std::string name = !named ? deck_name(i) : (pos_.heard ? "" : "ZULETZT ") + upper(pos_.room);
      const int end = named && pos_.heard ? bars - 8 - width(font_.label, deck_name(i)) : pos_.heard ? bars : 226;
      Font *font = marked && width(font_.value, name) <= end - 74 ? font_.value : font_.label;
      text(68, y + (font == font_.value ? 18 : 16), font, color, TextAlign::BASELINE_LEFT, shorten(font, name, end - 74), back);
      if (!pos_.heard) continue;
      if (named) text(bars - 8, y + 16, font_.label, marked ? color_->bar : color_->detail, TextAlign::BASELINE_RIGHT, deck_name(i), back);
      for (int bar = 0; bar < 5; ++bar)
        it_.filled_rectangle(bars + bar * 8, y + 5, 6, 11,
                             bar < pos_.levels[i] ? (marked ? white : color_->label) : marked ? shades.marked_off : color_->bar_off);
    }
  }

  // ---- Map of the beacon's or the chosen deck ---------------------------------------------------------
  Pixel on_map(float x, float y) const {
    return {origin_x_ + int(std::lround(x * plan_.width * scale_)),
            origin_y_ - int(std::lround(y * plan_.depth * scale_))};
  }
  bool contains_beacon(const akudiko_location::Room &room) const {
    return !elsewhere() && pos_.fix != Fix::none && pos_.x >= room.x && pos_.x <= room.x + room.width &&
           pos_.y >= room.y && pos_.y <= room.y + room.height;
  }
  // Pixels of a room on the map.
  struct Area {
    int left, top, right, bottom;
    bool contains(int x, int y) const { return x >= left && x <= right && y >= top && y <= bottom; }
  };
  Area area(const akudiko_location::Room &room) const {
    const Pixel corner = on_map(room.x, room.y + room.height), end = on_map(room.x + room.width, room.y);
    return {corner.x, corner.y, end.x, end.y};
  }
  // Several areas can belong to one room; the lines between them are not drawn.
  void room(size_t first, size_t end, Color inside, Color line) {
    std::vector<Area> areas;
    bool here = false;
    for (size_t i = first; i < end; ++i) {
      areas.push_back(area(plan_.rooms[i]));
      here = here || contains_beacon(plan_.rooms[i]);
    }
    for (const auto &each : areas)
      if (here) it_.filled_rectangle(each.left, each.top, each.right - each.left + 1, each.bottom - each.top + 1, inside);
    // A line is drawn where the pixel beyond it belongs to no area of the room.
    const auto edge = [&](int x, int y, int beyond_x, int beyond_y) {
      for (const auto &each : areas)
        if (each.contains(beyond_x, beyond_y)) return;
      it_.draw_pixel_at(x, y, line);
    };
    for (const auto &each : areas) {
      for (int x = each.left; x <= each.right; ++x) {
        edge(x, each.top, x, each.top - 1);
        edge(x, each.bottom, x, each.bottom + 1);
      }
      for (int y = each.top; y <= each.bottom; ++y) {
        edge(each.left, y, each.left - 1, y);
        edge(each.right, y, each.right + 1, y);
      }
    }
  }
  void map() {
    const int deck = page_.shown_deck();
    const bool here = !elsewhere();
    location_frame(deck_name(deck), "ZURÜCK");
    heading(upper(pos_.label), !here ? "" : pos_.fix == Fix::measured || pos_.remembered() ? age() : pos_.heard ? "UNGENAU" : "");
    if (plan_.empty()) {
      words("KEIN GRUNDRISS");
      return place();
    }
    scale_ = std::min((floor_plan.width - 1) / plan_.width, (floor_plan.height - 1) / plan_.depth);
    origin_x_ = floor_plan.x + int((floor_plan.width - plan_.width * scale_) / 2);
    origin_y_ = floor_plan.y + floor_plan.height - 1 - int((floor_plan.height - plan_.depth * scale_) / 2);
    it_.start_clipping(floor_plan.x, floor_plan.y, floor_plan.x + floor_plan.width, floor_plan.y + floor_plan.height);
    // One dot per metre.
    for (int x = 0; x <= int(plan_.width); ++x)
      for (int y = 0; y <= int(plan_.depth); ++y)
        it_.draw_pixel_at(origin_x_ + int(x * scale_), origin_y_ - int(y * scale_), net);
    const bool rooms = plan_.deck == deck;
    if (rooms) {
      for (size_t first = 0, end; first < plan_.rooms.size(); first = end) {
        for (end = first + 1; end < plan_.rooms.size() && plan_.rooms[end].joined;) ++end;
        room(first, end, plane, edge);
      }
    }
    // Measured distances of the pods on the deck of the beacon.
    for (size_t i = 0; here && i < plan_.anchors.size(); ++i) {
      const auto &anchor = plan_.anchors[i];
      if (!anchor.placed || anchor.deck != deck || !received(i)) continue;
      const Pixel p = on_map(anchor.x, anchor.y);
      it_.circle(p.x, p.y, std::min(200, int(std::lround(pos_.ranges[i] * scale_))), color_->accent);
    }
    if (rooms) {
      for (const auto &room : plan_.rooms) {
        const Pixel corner = on_map(room.x, room.y + room.height), end = on_map(room.x + room.width, room.y);
        // The target covers the name of its room, which is shown below the map.
        if (!contains_beacon(room) && width(font_.label, room.code) < end.x - corner.x && end.y - corner.y > 16)
          text((corner.x + end.x) / 2, (corner.y + end.y) / 2 + 6, font_.label, muted, TextAlign::BASELINE_CENTER, room.code);
      }
    }
    for (size_t i = 0; i < plan_.anchors.size(); ++i) {
      const auto &anchor = plan_.anchors[i];
      if (anchor.placed && anchor.deck == deck)
        star(on_map(anchor.x, anchor.y), received(i) ? color_->value : muted, received(i));
    }
    if (here && pos_.fix != Fix::none) {
      const Pixel p = on_map(pos_.x, pos_.y);
      if (pos_.fix == Fix::measured) {
        it_.horizontal_line(floor_plan.x, p.y, floor_plan.width, color_->primary);
        it_.vertical_line(p.x, floor_plan.y, floor_plan.height, color_->primary);
      }
      target(p, pos_.fix == Fix::measured ? std::max(6, std::min(40, int(pos_.error * scale_))) : 8);
    }
    it_.end_clipping();
    if (here && pos_.fix == Fix::measured) row(pos_.room.empty() ? deck_name(pos_.deck) : upper(pos_.room), "± " + decimal(pos_.error) + " M");
    else place();
  }

  // ---- Zoom: beacon in the centre, distances to the pods -------------------------------
  void zoom() {
    location_frame(deck_name(pos_.deck), "KARTE");
    if (pos_.fix != Fix::measured || plan_.empty()) {
      location_heading();
      words("ZU WENIGE ANKER");
      return place();
    }
    constexpr int cx = 140, rings = 4;
    const int cy = twin_angles ? 132 : 120, radius = twin_angles ? 55 : 68;
    std::vector<Box> occupied{{cx - 12, cy - 12, 24, 24}};
    float farthest = 1;
    for (size_t i = 0; i < plan_.anchors.size(); ++i) farthest = std::max(farthest, received(i) ? distance(i) : 0.0f);
    const float step = farthest <= 4 ? 1 : farthest <= 8 ? 2 : farthest <= 20 ? 5 : 10;
    const float scale = radius / (rings * step);
    for (int i = 1; i <= rings; ++i) it_.circle(cx, cy, radius * i / rings, net);
    for (int angle = 0; angle < 180; angle += 30) {
      const int dx = std::lround(radius * std::cos(angle * 3.14159f / 180)), dy = std::lround(radius * std::sin(angle * 3.14159f / 180));
      it_.line(cx - dx, cy - dy, cx + dx, cy + dy, plane);
    }
    for (size_t i = 0; i < plan_.anchors.size(); ++i) {
      const auto &anchor = plan_.anchors[i];
      if (!anchor.placed || anchor.deck != pos_.deck || !received(i)) continue;
      const Pixel p{cx + int(std::lround((anchor.x - pos_.x) * plan_.width * scale)),
                    cy - int(std::lround((anchor.y - pos_.y) * plan_.depth * scale))};
      it_.line(cx, cy, p.x, p.y, color_->accent);
      star(p, color_->value, true, 6);
      zoom_label(p, anchor.code + " " + decimal(pos_.ranges[i]), occupied);
    }
    target({cx, cy}, std::max(6, std::min(30, int(pos_.error * scale))));
    if (twin_angles) heading(upper(pos_.room), age());
    else text(58, 67, font_.label, color_->label, TextAlign::BASELINE_LEFT, upper(pos_.room));
    text(58, 187, font_.label, color_->accent, TextAlign::BASELINE_LEFT, format("RING %.0f M", step));
  }
  // Next to the star on the first free side; without space the label is omitted.
  void zoom_label(Pixel p, const std::string &value, std::vector<Box> &occupied) {
    constexpr int height = 15, space = 8;
    const int wide = width(font_.label, value);
    const Box places[] = {{p.x + space, p.y - height / 2, wide, height}, {p.x - space - wide, p.y - height / 2, wide, height},
                          {p.x - wide / 2, p.y - space - height, wide, height}, {p.x - wide / 2, p.y + space, wide, height}};
    for (const Box &place : places) {
      const int right_edge = place.x + place.width, bottom = place.y + place.height;
      bool free = place.x >= 56 && right_edge <= 226 && place.y >= (twin_angles ? 74 : 56) && bottom <= 190;
      for (const Box &other : occupied)
        free = free && (right_edge <= other.x || other.x + other.width <= place.x || bottom <= other.y ||
                        other.y + other.height <= place.y);
      if (!free) continue;
      occupied.push_back(place);
      text(place.x, bottom - 1, font_.label, color_->value, TextAlign::BASELINE_LEFT, value);
      return;
    }
  }
  float distance(size_t i) const {
    const auto &anchor = plan_.anchors[i];
    if (!anchor.placed || anchor.deck != pos_.deck) return 0;
    return std::hypot((anchor.x - pos_.x) * plan_.width, (anchor.y - pos_.y) * plan_.depth);
  }

  const akudiko_location::Page &page_;
  const akudiko_location::Plan &plan_;
  const akudiko_location::Position &pos_;
  const bool cube_;
  Space space_{};
  float cos_yaw_{1}, sin_yaw_{0}, wall_x_{0}, wall_y_{0}, near_x_{1}, near_y_{1}, scale_{1};
  int origin_x_{0}, origin_y_{0};
};

constexpr Box cube_area{56, 60, 170, 108};      // a tap brings the cube closer and back
// Reaction to a tap; `cube` selects the overview.
inline void touch_location(akudiko_location::Page &page, bool &cube, int x, int y) {
  if (page.position.label.empty()) return;
  if (next_button.contains(x, y)) return page.next_beacon();
  const bool action = action_button.contains(x, y, touch_margin);
  if (!action && beacon_button.contains(x, y)) return page.next_beacon();
  switch (page.level) {
    case Level::near:
      if (action || cube_area.contains(x, y)) page.level = Level::overview;
      return;
    case Level::map:
      if (action) page.level = Level::overview;
      else if (floor_plan.contains(x, y) && page.shown_deck() == page.position.deck) page.level = Level::zoom;
      return;
    case Level::zoom:
      if (action) page.level = Level::map;
      return;
    default:
      if (action) page.level = Level::map;
      else if (mode_switch.contains(x, y)) cube = !cube;
      else if (cube && page.placed() && cube_area.contains(x, y)) page.level = Level::near;
  }
}
}  // namespace akudiko_screens
