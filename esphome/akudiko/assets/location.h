#pragma once

// Location data sent by the integration. Pure parsing without device state.
// A malformed message yields an empty result, never a partly filled one.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <string>
#include <vector>

namespace akudiko_location {
constexpr int decks = 5;                // index 0 is deck -1
constexpr int lowest_deck = -1;
constexpr int beacons = 10;

struct Anchor {
  int deck{-1};                         // index, -1 = unknown
  bool placed{false};
  float x{0}, y{0};                     // 0..1 within the house
  std::string code;
};
struct Room {
  float x{0}, y{0}, width{0}, height{0};  // 0..1 within the house
  std::string code;
  bool joined{false};                     // further area of the room before
};
// "width,depth,deck;anchor,...;room,..." with metres/10 and hundredths of the
// house. Anchor: deck index, xx, yy ("--" if not surveyed), code. A room with the
// code "+" is a further area of the room before.
struct Plan {
  float width{0}, depth{0};             // metres
  int deck{-1};                         // deck of the rooms
  std::vector<Anchor> anchors;
  std::vector<Room> rooms;
  bool empty() const { return !(width > 0 && depth > 0); }
};

enum class Fix { none, approximate, measured };
// "label|deck|room|fix|x|y|error|age|heard/total|levels|ranges|index/count/next"
// with next = number of the beacon that follows for request(),
// or "!message" if there is nothing to show.
struct Position {
  std::string message, label, room;
  int deck{-1};
  Fix fix{Fix::none};
  float x{0}, y{0}, error{0};           // house share 0..1, error in metres
  int age{0}, heard{0}, total{0}, index{0}, count{0}, next{0};
  std::array<int, decks> levels{};
  std::vector<float> ranges;            // metres per anchor, NAN = not received
  // Without reception, deck and room are those of the last one, "age" seconds ago.
  bool remembered() const { return heard == 0 && (deck >= 0 || !room.empty()); }
};

inline std::vector<std::string> split(const std::string &text, char separator) {
  std::vector<std::string> parts;
  size_t begin = 0;
  while (true) {
    const size_t end = text.find(separator, begin);
    parts.push_back(text.substr(begin, end - begin));
    if (end == std::string::npos) return parts;
    begin = end + 1;
  }
}
// Whole non-negative number with at most four digits.
inline bool number(const std::string &text, int &value) {
  if (text.empty() || text.size() > 4) return false;
  value = 0;
  for (const char c : text) {
    if (c < '0' || c > '9') return false;
    value = value * 10 + (c - '0');
  }
  return true;
}
inline bool share(const std::string &text, size_t position, float &value) {
  int raw;
  if (text.size() < position + 2 || !number(text.substr(position, 2), raw)) return false;
  value = float(raw) / 99.0f;
  return true;
}
inline bool pair(const std::string &text, int &first, int &second) {
  const auto parts = split(text, '/');
  return parts.size() == 2 && number(parts[0], first) && number(parts[1], second);
}
inline bool selection(const std::string &text, Position &position) {
  const auto parts = split(text, '/');
  return parts.size() == 3 && number(parts[0], position.index) && number(parts[1], position.count) &&
         number(parts[2], position.next) && position.next < beacons;
}
inline bool deck_index(const std::string &text, int &deck) {
  if (text.empty()) {
    deck = -1;
    return true;
  }
  return number(text, deck) && deck < decks;
}

inline Plan parse_plan(const std::string &text) {
  const auto sections = split(text, ';');
  Plan plan;
  if (sections.size() != 3) return {};
  const auto head = split(sections[0], ',');
  int width, depth;
  if (head.size() != 3 || !number(head[0], width) || !number(head[1], depth) || !deck_index(head[2], plan.deck))
    return {};
  plan.width = width / 10.0f;
  plan.depth = depth / 10.0f;
  if (!sections[1].empty()) {
    for (const auto &entry : split(sections[1], ',')) {
      Anchor anchor;
      if (entry.size() < 5 || !(entry[0] == '-' || deck_index(entry.substr(0, 1), anchor.deck))) return {};
      if (entry.compare(1, 4, "----") != 0) {
        if (!share(entry, 1, anchor.x) || !share(entry, 3, anchor.y)) return {};
        anchor.placed = true;
      }
      anchor.code = entry.substr(5);
      plan.anchors.push_back(anchor);
    }
  }
  if (!sections[2].empty()) {
    for (const auto &entry : split(sections[2], ',')) {
      Room room;
      if (!share(entry, 0, room.x) || !share(entry, 2, room.y) || !share(entry, 4, room.width) ||
          !share(entry, 6, room.height)) return {};
      room.code = entry.substr(8);
      if (room.code == "+") {
        room.joined = !plan.rooms.empty();
        room.code.clear();
      }
      plan.rooms.push_back(room);
    }
  }
  return plan;
}

inline Position parse_position(const std::string &text) {
  Position result;
  if (text.empty()) return result;
  if (text[0] == '!') {
    result.message = text.substr(1);
    return result;
  }
  const auto fields = split(text, '|');
  int fix, x = 0, y = 0, error = 0;
  if (fields.size() != 12 || !deck_index(fields[1], result.deck) || !number(fields[3], fix) || fix > 2 ||
      !number(fields[7], result.age) || !pair(fields[8], result.heard, result.total) ||
      fields[9].size() != decks || !selection(fields[11], result)) return {};
  if (fix > 0 && (!number(fields[4], x) || !number(fields[5], y) || x > 99 || y > 99)) return {};
  if (fix == 2 && !number(fields[6], error)) return {};
  result.label = fields[0];
  result.room = fields[2];
  result.fix = static_cast<Fix>(fix);
  result.x = x / 99.0f;
  result.y = y / 99.0f;
  result.error = error / 10.0f;
  for (int i = 0; i < decks; ++i) {
    if (fields[9][i] < '0' || fields[9][i] > '5') return {};
    result.levels[i] = fields[9][i] - '0';
  }
  if (!fields[10].empty()) {
    for (const auto &entry : split(fields[10], ',')) {
      int range;
      if (entry == "-") result.ranges.push_back(NAN);
      else if (number(entry, range)) result.ranges.push_back(range / 10.0f);
      else return {};
    }
  }
  return result;
}

// State of the location page. Runs on the main loop.
// "near" is the cube around the beacon and the anchors that receive it.
enum class Level { overview, near, map, zoom };
struct Page {
  static constexpr uint32_t closing_ms = 3000;     // not drawn for this long = closed
  static constexpr uint32_t idle_ms = 120000;      // return to the clock

  Plan plan;
  Position position;
  uint32_t received_ms{0}, drawn_ms{0}, touched_ms{0};
  bool open{false};
  Level level{Level::overview};
  int beacon{0};                        // number of the requested beacon
  int deck{-1};                         // deck chosen by swiping, -1 = deck of the beacon
  float yaw{0.56f};                     // rotation of the cube in radians

  void receive(const std::string &text, uint32_t now) {
    position = parse_position(text);
    received_ms = now;
  }
  // What Home Assistant shall send: "beacon" or "beacon:deck".
  std::string request() const {
    return std::to_string(beacon) + (deck < 0 ? "" : ":" + std::to_string(deck));
  }
  int shown_deck() const { return deck < 0 ? position.deck : deck; }
  // The map refers to the plan, so its distances need the same anchors.
  bool consistent() const { return position.ranges.size() == plan.anchors.size(); }

  void drawn(uint32_t now) {
    if (!open) touched_ms = now;
    open = true;
    drawn_ms = now;
  }
  // Forgets the location as soon as the page is no longer shown.
  void close_if_hidden(uint32_t now) {
    if (!open || now - drawn_ms < closing_ms) return;
    open = false;
    level = Level::overview;
    deck = -1;
    position = {};
    plan = {};
  }
  bool idle(uint32_t now) const { return open && now - touched_ms >= idle_ms; }
  void rotate() {
    yaw += 0.021f;                      // one revolution per minute at 5 steps/s
    if (yaw >= 6.2832f) yaw -= 6.2832f;
  }
  void select_beacon(int number) {
    if (number < 0 || number >= beacons) return;
    beacon = number;
    deck = -1;
  }
  // Home Assistant names the next one, because beacons without reception are skipped.
  void next_beacon() {
    if (position.count >= 2) select_beacon(position.next);
  }
  // Whether the anchors that receive the beacon can be shown around it.
  bool placed() const { return position.heard > 0 && position.deck >= 0 && position.fix != Fix::none && !plan.empty(); }
  bool rotating(bool cube) const { return !position.label.empty() && (level == Level::near || (level == Level::overview && cube)); }
  // Up or down one deck. Only the deck list and the map show a chosen deck.
  void swipe_deck(bool cube, int step) {
    if (position.label.empty() || level == Level::zoom || rotating(cube)) return;
    const int from = shown_deck() < 0 ? -lowest_deck : shown_deck();  // otherwise start at deck 0
    deck = std::max(0, std::min(decks - 1, from + step));
  }
};
inline Page page;
}  // namespace akudiko_location
