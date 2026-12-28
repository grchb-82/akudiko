#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <string>
#include <utility>
#include <vector>

// State of the battle, the hidden game of the LCARS designs. The integration decides what happens and
// sends it as one text; this file only keeps it and tells which part of it is to be seen at the moment.
namespace akudiko_battle {

constexpr uint32_t idle_limit = 180000;      // without any order the battle ends
constexpr uint32_t answer_limit = 3000;      // a key waits so long for Home Assistant
constexpr uint32_t silent_step = 900;        // for effects without a sound

enum class Place { open, asteroids, storm, nebula };
// How the ship looks: its drawing (see battle_fleet.h), its kind, its size in pixels, and numbers for ships made by dice.
struct Shape { int drawing{0}, kind{0}, size{30}, arms{3}, length{84}, width{22}, hook{-8}, ring{0}, turn{14}; };
constexpr int blueprint_drawing = 11;

// One effect, with the energy and the shields of both sides after it. Codes: a target locked, p/P phaser
// hits/misses, t/T torpedo hits/misses, s/S shields up/down, q new frequency of the shields, v evading,
// i scan, b free order, e/f hit by beam/torpedo, g/k the same with shields, z our shields failed, x they
// miss, c cloaked, j our lock is disturbed, h energy found, d damage at the target, y its shields failed,
// u it got used to our weapon, m it repairs itself, o both escaped, w won, l lost.
struct Step {
  char code{'a'};
  int own{100}, foe{100}, own_shield{100}, foe_shield{0};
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
    case 'q': return "NEUE FREQUENZ";
    case 'v': return "AUSWEICHEN";
    case 'i': return "SCAN";
    case 'b': return "AUSGEFÜHRT";
    case 'e': case 'f': return "GETROFFEN";
    case 'g': case 'k': return "SCHILDTREFFER";
    case 'z': return "SCHILDE WEG";
    case 'x': return "VERFEHLT";
    case 'c': return "ZIEL GETARNT";
    case 'j': return "GESTÖRT";
    case 'h': return "HILFSENERGIE";
    case 'd': return "PANNE DRÜBEN";
    case 'y': return "SCHILDE DURCH";
    case 'u': return "ANGEPASST";
    case 'm': return "REPARATUR";
    case 'o': return "ENTKOMMEN";
    case 'w': return "GEWONNEN";
    case 'l': return "VERLOREN";
    default: return "";
  }
}
enum class Plan { cruise, attack, retreat };

class Game {
 public:
  std::string name, people, rank;
  int color{0}, sound{0}, mission{1}, torpedoes{0}, points{0};
  Place place{Place::open};
  bool shields{false}, hidden{false}, record{false}, damaged{false};
  Plan plan{Plan::cruise};
  Shape shape;
  std::vector<Step> steps;
  int frequency{50};                 // ours, set on the display or by voice

  // number|name|people|color|sound|drawing:kind:size:a:l:w:h:r:t|place|mission|torpedoes|shields|hidden|pose|
  // their frequency|disturbance|code:own:foe:own shields:their shields,...|points|rank|record
  // An empty or damaged text ends the battle. Returns whether there are new effects; with the same number
  // as before only the other values have changed.
  bool receive(const std::string &text, uint32_t now) {
    const auto fields = split(text, '|');
    if (fields.size() != 18 || fields[1].empty()) {
      clear();
      return false;
    }
    const bool again = active_ && fields[0] == serial_ && !steps.empty();
    serial_ = fields[0];
    name = fields[1];
    people = fields[2];
    color = number(fields[3], 0, 7);
    sound = number(fields[4], 0, 3);
    const auto form = split(fields[5], ':');
    if (form.size() == 9)
      shape = Shape{number(form[0], 0, blueprint_drawing), number(form[1], 0, 3), number(form[2], 15, 43), number(form[3], 1, 8),
                    number(form[4], 20, 100), number(form[5], 4, 50), number(form[6], -40, 40), number(form[7], 0, 60), number(form[8], 0, 359)};
    place = Place(number(fields[6], 0, 3));
    mission = number(fields[7], 1, 999);
    torpedoes = number(fields[8], 0, 9);
    shields = fields[9] == "1";
    hidden = fields[10] == "1";
    const int pose = number(fields[11], 0, 5);
    plan = Plan(pose % 3);
    damaged = pose >= 3;
    their_frequency_ = number(fields[12], -1, 100);
    disturbance_ = number(fields[13], -100, 100);
    points = number(fields[15], 0, 999999);
    rank = fields[16];
    record = fields[17] == "1";
    if (again) return false;
    steps.clear();
    for (const auto &effect : split(fields[14], ',')) {
      const auto parts = split(effect, ':');
      if (parts.size() == 5 && parts[0].size() == 1 && steps.size() < 8)
        steps.push_back({parts[0][0], number(parts[1], 0, 100), number(parts[2], 0, 100), number(parts[3], 0, 100),
                         number(parts[4], 0, 100), silent_step});
    }
    if (steps.empty()) {
      clear();
      return false;
    }
    if (steps[0].code == 'a') wings_ = 0;
    active_ = true;
    begun_ = used_ = now;
    waiting_ = false;
    return true;
  }
  void clear() {
    active_ = waiting_ = dragging_ = false;
    steps.clear();
  }

  // The nearer our frequency is to theirs, the better is the lock; the integration calculates it in the same way.
  bool tuned() const { return their_frequency_ >= 0; }
  int lock() const {
    const int fit = tuned() ? std::max(0, 100 - std::abs(frequency - their_frequency_) * 100 / 50) : 100;
    return std::max(10, std::min(100, fit - disturbance_));
  }
  // Moving a finger up or down on the display searches the frequency.
  bool drag(int across, int down) {
    if (!active_ || !tuned() || over()) return false;
    if (!dragging_ && (std::abs(down) < 18 || std::abs(down) < std::abs(across))) return false;
    if (!dragging_) before_ = frequency;
    dragging_ = true;
    frequency = std::max(0, std::min(100, before_ - down / 2));
    return true;
  }
  bool dragged() { return std::exchange(dragging_, false); }

  // The ship turns and moves its wings. Both stand still while the microphone needs the processor.
  void advance(uint32_t now, bool listening) {
    const uint32_t passed = std::min<uint32_t>(now - advanced_, 400);
    advanced_ = now;
    if (listening) return;
    turned_ += passed;
    if (moving(now)) return;
    const float target = plan == Plan::attack ? 1 : plan == Plan::retreat ? -1 : 0, step = passed / 1000.0f;
    wings_ = wings_ < target ? std::min(target, wings_ + step) : std::max(target, wings_ - step);
  }
  float yaw() const { return 0.5f + float(turned_ % 10472u) * 0.0006f; }
  float roll() const { return 0.12f * std::sin(float(turned_ % 5712u) * 0.0011f); }
  // From -1 for the retreat to 1 for the attack, with a soft start and end.
  float wings() const {
    const float part = std::fabs(wings_);
    return std::copysign(part * part * (3 - 2 * part), wings_);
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
  bool over() const { return !steps.empty() && steps.back().is("wlo"); }
  bool lost() const { return over() && steps.back().code == 'l'; }
  bool escaped() const { return over() && steps.back().code == 'o'; }
  // The result covers the target as soon as the last effect has been seen.
  bool result_shown(uint32_t now) const {
    return over() && position(now) + 1 == steps.size() && !(escaped() && moving(now));
  }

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
  bool active_{false}, waiting_{false}, dragging_{false};
  uint32_t begun_{0}, used_{0}, pressed_{0}, advanced_{0}, turned_{0};
  std::string serial_;
  int their_frequency_{-1}, disturbance_{0}, before_{50};
  float wings_{0};
};

inline Game game;

}  // namespace akudiko_battle
