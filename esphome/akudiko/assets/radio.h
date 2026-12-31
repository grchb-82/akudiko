#pragma once
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>
#include "lcars.h"

// The page "Radio": which station Home Assistant has chosen, and whether it is to be heard.
// Home Assistant finds the stations and starts them; the display only asks for it.
namespace akudiko_radio {
constexpr uint32_t patience = 20000;                 // ms until a station that does not begin counts as missing

// "place|count|filter|name", the place counted from 1; without stations the name tells why.
struct Station {
  std::string name, filter;
  int place{0}, count{0};

  bool operator==(const Station &) const = default;
};
inline Station parse_station(const std::string &text) {
  Station station;
  int used = 0;
  if (std::sscanf(text.c_str(), "%3d|%3d|%n", &station.place, &station.count, &used) != 2 || used == 0) return {};
  const size_t end = text.find('|', used);
  if (end == std::string::npos || station.count < 0 || station.place < 0 || station.place > station.count) return {};
  station.filter = text.substr(used, end - used);
  station.name = text.substr(end + 1);
  return station;
}

// Search terms, separated by commas
inline std::vector<std::string> parse_terms(const std::string &text) {
  std::vector<std::string> terms;
  for (size_t begin = 0; begin < text.size();) {
    const size_t end = std::min(text.find(',', begin), text.size());
    if (end > begin) terms.push_back(text.substr(begin, end - begin));
    begin = end + 1;
  }
  return terms;
}
// The term after the present one; empty means the stations of all terms.
inline std::string next_term(const std::vector<std::string> &terms, const std::string &present) {
  if (terms.size() < 2) return "";                   // nothing to choose
  if (present.empty()) return terms.front();
  const auto found = std::find(terms.begin(), terms.end(), present);
  return found == terms.end() || found + 1 == terms.end() ? "" : *(found + 1);
}

// Another player that Home Assistant uses instead of this device: "state|volume|name", 0 is off,
// 1 begins, 2 plays. 3 names one that could not play the station. Empty if the device plays itself.
struct Remote {
  int state{0}, volume{0};
  std::string name;

  bool failed() const { return !name.empty() && state == 3; }
  bool used() const { return !name.empty() && !failed(); }
  bool on() const { return used() && state > 0; }
  bool operator==(const Remote &) const = default;
};
inline Remote parse_remote(const std::string &text) {
  Remote remote;
  int used = 0;
  if (std::sscanf(text.c_str(), "%1d|%3d|%n", &remote.state, &remote.volume, &used) != 2 || used == 0) return {};
  remote.name = text.substr(used);
  return remote;
}

enum class Ending { none, stopped, broken };         // "broken" is nobody's wish, Home Assistant starts it again

// What was wanted and what the player really does
class Session {
 public:
  void request(uint32_t now) {
    if (!on()) requested_ = now | 1;
  }
  void stop(uint32_t now) {
    requested_ = 0;
    if (started_) stopped_ = now | 1;
  }
  // Another station; the time counts from the beginning again.
  void changed(uint32_t now) {
    if (started_) started_ = now | 1;
  }
  Ending tick(bool plays, bool sounds, uint32_t now) {
    // If the player goes on, the next station has begun before the last one was over.
    if (plays && (!started_ || (stopped_ && now - stopped_ >= 2000))) {
      started_ = now | 1;
      requested_ = stopped_ = 0;
      sounded_ = false;
    }
    if (plays && sounds) sounded_ = true;
    if (requested_ && now - requested_ >= patience) requested_ = 0;
    if (plays) return Ending::none;
    const bool ended = started_ != 0;
    started_ = 0;
    const Ending ending = !ended ? Ending::none : stopped_ ? Ending::stopped : Ending::broken;
    stopped_ = 0;
    // Home Assistant will probably start it again.
    if (ending == Ending::broken) requested_ = now | 1;
    return ending;
  }
  bool on() const { return requested_ || (started_ && !stopped_); }
  bool playing() const { return started_ && !stopped_ && sounded_; }
  int minutes(uint32_t now) const { return started_ ? int((now - started_) / 60000) : 0; }

 private:
  uint32_t requested_{0}, started_{0}, stopped_{0};
  bool sounded_{false};
};

// Fields of the page; the rest of the display starts and stops, like the button for it.
enum class Key { toggle, next, louder, quieter };
inline Key key_at(int x, int y) {
  using namespace akudiko_lcars;
  return action_button.contains(x, y) ? Key::next : mode_button.contains(x, y) ? Key::louder
         : days_button.contains(x, y) ? Key::quieter : Key::toggle;
}

inline Station station;
inline Remote remote;
inline Session session;
inline std::vector<std::string> terms;
}  // namespace akudiko_radio
