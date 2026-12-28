#pragma once
#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <string>
#include <vector>

// State of the battle, the hidden game of the LCARS designs. The integration decides what happens and
// sends it as one text; this file only keeps it and tells which part of it is to be seen at the moment.
namespace akudiko_battle {

constexpr uint32_t idle_limit = 180000;      // without any order the battle ends
constexpr uint32_t answer_limit = 3000;      // a key waits so long for Home Assistant
constexpr uint32_t silent_step = 900;        // for effects without a sound

enum class Place { open, asteroids, storm, nebula };
struct Shape { int arms{3}, length{84}, width{22}, hook{-8}, ring{0}, turn{14}; };

// One effect, with the energy of both sides after it. Codes: a target locked, p/P phaser hits/misses,
// t/T torpedo hits/misses, s/S shields up/down, v evading, e/f hit by beam/torpedo, g/k the same with
// shields, x they miss, c cloaked, h energy found, d damage at the target, w won, l lost.
struct Step {
  char code{'a'};
  int own{100}, foe{100};
  uint32_t duration{silent_step};
  bool is(const char *codes) const { return std::string(codes).find(code) != std::string::npos; }
};

inline const char *line_of(char code) {
  switch (code) {
    case 'a': return "ZIEL ERFASST";
    case 'p': case 't': return "TREFFER";
    case 'P': case 'T': return "VORBEI";
    case 's': return "SCHILDE HOCH";
    case 'S': return "SCHILDE UNTEN";
    case 'v': return "AUSWEICHEN";
    case 'e': case 'f': return "GETROFFEN";
    case 'g': case 'k': return "SCHILDE HALTEN";
    case 'x': return "VERFEHLT";
    case 'c': return "ZIEL GETARNT";
    case 'h': return "HILFSENERGIE";
    case 'd': return "PANNE DRÜBEN";
    case 'w': return "GEWONNEN";
    case 'l': return "VERLOREN";
    default: return "";
  }
}
inline const char *kind_name(int kind) {
  static constexpr const char *names[] = {"JÄGER", "KREUZER", "RAIDER", "SPÄHER"};
  return kind >= 0 && kind < 4 ? names[kind] : "";
}

class Game {
 public:
  std::string name, rank;
  int kind{0}, mission{1}, torpedoes{0}, points{0};
  Place place{Place::open};
  bool shields{false}, hidden{false}, record{false};
  Shape shape;
  std::vector<Step> steps;

  // number|name|kind|place|mission|torpedoes|shields|hidden|a:l:w:h:r:t|code:own:foe,...|points|rank|record
  // An empty or damaged text ends the battle.
  void receive(const std::string &text, uint32_t now) {
    const auto fields = split(text, '|');
    active_ = fields.size() == 13 && !fields[1].empty();
    if (!active_) return clear();
    name = fields[1];
    kind = number(fields[2], 0, 3);
    place = Place(number(fields[3], 0, 3));
    mission = number(fields[4], 1, 999);
    torpedoes = number(fields[5], 0, 9);
    shields = fields[6] == "1";
    hidden = fields[7] == "1";
    const auto form = split(fields[8], ':');
    if (form.size() == 6)
      shape = Shape{number(form[0], 1, 8), number(form[1], 20, 100), number(form[2], 4, 50), number(form[3], -40, 40),
                    number(form[4], 0, 60), number(form[5], 0, 359)};
    steps.clear();
    for (const auto &effect : split(fields[9], ',')) {
      const auto parts = split(effect, ':');
      if (parts.size() == 3 && parts[0].size() == 1 && steps.size() < 4)
        steps.push_back({parts[0][0], number(parts[1], 0, 100), number(parts[2], 0, 100), silent_step});
    }
    if (steps.empty()) return clear();
    points = number(fields[10], 0, 999999);
    rank = fields[11];
    record = fields[12] == "1";
    begun_ = used_ = now;
    waiting_ = false;
  }
  void clear() {
    active_ = waiting_ = false;
    steps.clear();
  }

  bool active() const { return active_; }
  // The step that is to be seen; the last one stays.
  size_t position(uint32_t now) const {
    uint32_t passed = now - begun_;
    size_t at = 0;
    while (at + 1 < steps.size() && passed >= steps[at].duration) passed -= steps[at++].duration;
    return at;
  }
  const Step &step(uint32_t now) const { return steps[position(now)]; }
  bool moving(uint32_t now) const {
    uint32_t total = 0;
    for (const auto &step : steps) total += step.duration;
    return now - begun_ < total;
  }
  // Share of the present step, for a torpedo on its way.
  float progress(uint32_t now) const {
    uint32_t passed = now - begun_;
    const size_t at = position(now);
    for (size_t i = 0; i < at; ++i) passed -= steps[i].duration;
    return std::min(1.0f, float(passed) / std::max<uint32_t>(1, steps[at].duration));
  }
  bool over() const { return !steps.empty() && steps.back().is("wl"); }
  bool won() const { return over() && steps.back().code == 'w'; }
  // The result covers the target as soon as the last effect has been seen.
  bool result_shown(uint32_t now) const { return over() && position(now) + 1 == steps.size(); }

  // A target that cloaks itself in this turn is still to be seen before.
  bool cloaked(uint32_t now) const {
    for (size_t i = position(now) + 1; i < steps.size(); ++i)
      if (steps[i].code == 'c') return false;
    return hidden;
  }

  // Keys count when nothing moves any more.
  bool press(uint32_t now) {
    if (!active_ || moving(now) || busy(now)) return false;
    waiting_ = true;
    pressed_ = used_ = now;
    return true;
  }
  bool busy(uint32_t now) const { return waiting_ && now - pressed_ < answer_limit; }
  void used(uint32_t now) { used_ = now; }
  bool idle(uint32_t now) const { return now - used_ >= idle_limit; }

 private:
  static std::vector<std::string> split(const std::string &text, char mark) {
    std::vector<std::string> parts;
    size_t begin = 0;
    for (size_t end; (end = text.find(mark, begin)) != std::string::npos; begin = end + 1)
      parts.push_back(text.substr(begin, end - begin));
    parts.push_back(text.substr(begin));
    return parts;
  }
  static int number(const std::string &text, int low, int high) {
    return std::max(low, std::min(high, int(std::strtol(text.c_str(), nullptr, 10))));
  }
  bool active_{false}, waiting_{false};
  uint32_t begun_{0}, used_{0}, pressed_{0};
};

inline Game game;

}  // namespace akudiko_battle
