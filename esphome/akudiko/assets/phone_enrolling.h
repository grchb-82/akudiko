#pragma once
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>
#include "phone_keys.h"

// Page "iPhone anlernen" of the settings: choose a person, pair the phone, hand its key over
// to the integration. Drawing, Bluetooth and network are elsewhere.
namespace akudiko_phone {
constexpr uint32_t pairing_time = 120000;   // ms in which the phone can be paired
constexpr uint32_t choosing_time = 60000;   // ms without a touch until the page closes

// After the registration the integration may offer two choices: shall the devices show the place of
// the phone, and shall Home Assistant get its room.
enum class Phase { closed, loading, choose, preparing, visible, pairing, saving, ask_place, ask_room, noting, finished, failed };
enum Choice : uint8_t { show_place = 1, share_room = 2 };
// Whether a person may register a phone here, decided by the integration.
enum class Permission { given, needs_code, needs_beacon };
// Progress of the Bluetooth connection.
enum class Pairing { off, preparing, visible, connected, paired, refused, failed };

struct Person {
  std::string name;
  Permission permission{Permission::given};
};

class Session {
 public:
  Phase phase() const { return phase_; }
  bool active() const { return phase_ != Phase::closed; }
  // The antenna belongs to the page; the search for beacons has to wait.
  bool uses_bluetooth() const { return phase_ >= Phase::preparing && phase_ <= Phase::saving; }
  const std::vector<Person> &persons() const { return persons_; }
  int person() const { return person_; }
  const std::string &name() const { return name_; }  // shown by the phone in its Bluetooth settings
  const char *problem() const { return problem_; }
  // The phone does not have the rank of its owner yet.
  bool without_rank() const { return without_rank_; }
  int seconds_left(uint32_t now) const {
    const uint32_t passed = now - paired_since_;
    return passed < pairing_time ? int((pairing_time - passed + 999) / 1000) : 0;
  }

  void open(uint32_t now) {
    close();
    set(Phase::loading, now);
  }
  void close() {
    offers_choices_ = false;
    persons_.clear();
    person_ = 0;
    phase_ = Phase::closed;
  }
  void fail(const char *problem, uint32_t now) {
    if (!active()) return;
    problem_ = problem;
    set(Phase::failed, now);
  }
  // "name|permission;..." from the integration, the nearest person first; "?" if it offers choices.
  void receive(const std::string &list, uint32_t now) {
    if (phase_ != Phase::loading) return;
    for (size_t begin = 0; begin < list.size();) {
      const size_t end = std::min(list.find(';', begin), list.size()), bar = list.find('|', begin);
      if (list.compare(begin, end - begin, "?") == 0) offers_choices_ = true;
      if (bar < end) {
        const int permission = std::atoi(list.c_str() + bar + 1);
        persons_.push_back({list.substr(begin, bar - begin),
                            permission == 0   ? Permission::given
                            : permission == 1 ? Permission::needs_code
                                              : Permission::needs_beacon});
      }
      begin = end + 1;
    }
    if (persons_.empty()) fail("KEINE PERSON", now);
    else set(Phase::choose, now);
  }
  void next_person(uint32_t now) {
    if (phase_ != Phase::choose) return;
    person_ = (person_ + 1) % int(persons_.size());
    started_ = now;
  }
  // Whether the buttons mean yes and no.
  bool asks() const { return phase_ == Phase::ask_place || phase_ == Phase::ask_room; }
  void answer(bool yes, uint32_t now) {
    if (!asks()) return;
    if (yes) choices_ |= phase_ == Phase::ask_place ? show_place : share_room;
    noted_ = false;
    set(phase_ == Phase::ask_place ? Phase::ask_room : Phase::noting, now);
  }
  // iOS hides a device whose name it already knows, so every attempt gets a new one.
  void start(uint16_t number, uint32_t now) {
    if (phase_ != Phase::choose || persons_[person_].permission != Permission::given) return;
    char text[16];
    std::snprintf(text, sizeof(text), "AKUDIKO %04X", number);
    name_ = text;
    begun_ = false;
    paired_since_ = now;
    set(Phase::preparing, now);
  }

  // Hardware: antenna_free(), begin(name), pairing(), key(Key &), end(), send(person, key), note(person, choices)
  // and saved() with 0 while busy, otherwise the answer of the integration. True if the display changes.
  template<class Hardware> bool tick(uint32_t now, Hardware &hw) {
    const Phase before = phase_;
    const int seconds = seconds_left(now);
    switch (phase_) {
      case Phase::loading:
        if (now - started_ >= 8000) fail("KEINE ANTWORT", now);
        break;
      case Phase::choose:
      case Phase::ask_place:
      case Phase::ask_room:
        if (now - started_ >= choosing_time) close();
        break;
      case Phase::preparing:
      case Phase::visible:
      case Phase::pairing: pair(now, hw); break;
      case Phase::saving:
        if (const int answer = hw.saved(); answer != 0) finish(answer, now);
        break;
      case Phase::noting: note(now, hw); break;
      default: break;
    }
    if (!uses_bluetooth() || phase_ == Phase::saving) hw.end();
    if (phase_ == before && uses_bluetooth() && seconds != shown_) {
      shown_ = seconds;
      return true;
    }
    return phase_ != before;
  }

 private:
  void set(Phase phase, uint32_t now) {
    phase_ = phase;
    started_ = now;
  }
  template<class Hardware> void pair(uint32_t now, Hardware &hw) {
    if (now - paired_since_ >= pairing_time) return fail("ZEIT ABGELAUFEN", now);
    if (!begun_) {
      if (now - started_ >= 10000) return fail("FUNK BELEGT", now);
      if (!hw.antenna_free()) return;
      if (!hw.begin(name_)) return fail("SPEICHER VOLL", now);
      begun_ = true;
      return;
    }
    switch (hw.pairing()) {
      case Pairing::visible: if (phase_ != Phase::visible) set(Phase::visible, now); break;
      case Pairing::connected: if (phase_ != Phase::pairing) set(Phase::pairing, now); break;
      case Pairing::refused: fail("NICHT GEKOPPELT", now); break;
      case Pairing::off:
      case Pairing::failed: fail("BLUETOOTH FEHLER", now); break;
      case Pairing::paired: hand_over(now, hw); break;
      case Pairing::preparing: break;
    }
  }
  template<class Hardware> void hand_over(uint32_t now, Hardware &hw) {
    Key key{};
    if (!hw.key(key)) fail("KEIN SCHLÜSSEL", now);
    else if (hw.send(person_, key)) set(Phase::saving, now);
    else fail("NICHT GESPEICHERT", now);
    wipe(key.data(), key.size());
  }
  // The phone is registered in any case; without an answer the options of the beacon remain.
  template<class Hardware> void note(uint32_t now, Hardware &hw) {
    if (!noted_) {
      noted_ = hw.note(person_, choices_);
      if (!noted_ && now - started_ >= 5000) fail("NICHT GESPEICHERT", now);
    } else if (const int answer = hw.saved(); answer != 0) {
      if (answer == 1) set(Phase::finished, now);
      else fail("NICHT GESPEICHERT", now);
    }
  }
  // Answers of the integration, see phones.py.
  void finish(int answer, uint32_t now) {
    switch (answer) {
      case 1:
      case 4:
        without_rank_ = answer == 4;
        choices_ = 0;
        return set(offers_choices_ ? Phase::ask_place : Phase::finished, now);
      case 2: return fail("SCHON VERGEBEN", now);
      case 3: return fail("LISTE VOLL", now);
      default: return fail("NICHT GESPEICHERT", now);
    }
  }

  Phase phase_{Phase::closed};
  uint32_t started_{0}, paired_since_{0};
  bool begun_{false}, without_rank_{false}, offers_choices_{false}, noted_{false};
  uint8_t choices_{0};
  int shown_{0};
  std::vector<Person> persons_;
  int person_{0};
  std::string name_;
  const char *problem_{""};
};
inline Session session;
}  // namespace akudiko_phone
