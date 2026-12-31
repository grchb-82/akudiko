#pragma once
#include <cstdio>
#include <memory>
#include <string>
#include "doorbell_sound.h"
#include "transfer.h"

// What a device knows of the doorbell: the pattern that it has learnt itself, the one of another
// AKUDIKO that the integration hands out, and sounds that were taken for the doorbell by mistake.
// The own pattern always comes first. The integration compares "state" with what it wants
// and answers with an order.
namespace akudiko_doorbell {
// Names in the permanent memory; the first one is that of versions up to 0.7.10.
constexpr uint32_t early_place = 0x4B4C4E48, own_place = 0x4B4C4E49, shared_place = 0x4B4C4E4A, mistake_place = 0x4B4C4E50;

// "Flash" has load(place, object) and save(place, object).
class Memory {
 public:
  enum class Outcome : char { none = '-', kept = 'k', alike = 'a', nothing = 'n' };

  explicit Memory(Listener &listener) : listener_(listener) {}

  template<class Flash> void load(Flash &flash) {
    if (!flash.load(own_place, own_)) {
      own_.length = 0;
      auto early = std::make_unique<EarlyPattern>();
      if (flash.load(early_place, *early)) own_ = early->pattern();
    }
    if (!flash.load(shared_place, shared_)) shared_.length = 0;
    for (size_t i = 0; i < Listener::most_mistakes; ++i) {
      Mistake &mistake = listener_.mistakes()[i];
      if (!flash.load(mistake_place + i, mistake) || mistake.sound.length < 1 || mistake.sound.length > longest) mistake.number = 0;
    }
    choose();
  }
  const Pattern &own() const { return own_; }
  bool has_own() const { return own_.valid(); }
  bool has_shared() const { return shared_.valid(); }
  uint32_t shared_mark() const { return mark(shared_); }

  // The device has learnt the doorbell. What was a mistake before may be the doorbell now.
  template<class Flash> void learnt(const Pattern &pattern, Flash &flash) {
    own_ = pattern;
    flash.save(own_place, own_);
    choose();
    for (size_t i = 0; i < Listener::most_mistakes; ++i) {
      Mistake &mistake = listener_.mistakes()[i];
      if (mistake.number > 0 && listener_.too_alike(mistake.sound)) drop(i, flash);
    }
  }
  template<class Flash> void forget_own(Flash &flash) {
    own_.length = 0;
    flash.save(own_place, own_);
    choose();
  }
  // Without a valid pattern the one of the other device is forgotten.
  template<class Flash> void share(const Pattern *pattern, Flash &flash) {
    if (pattern != nullptr && pattern->valid()) shared_ = *pattern;
    else shared_.length = 0;
    flash.save(shared_place, shared_);
    if (!has_own()) choose();
  }

  // Something was recognised; for a while it can be called a mistake.
  void heard(uint32_t now) {
    heard_ = true;
    heard_at_ = now;
  }
  template<class Flash> void mistaken(uint32_t now, Flash &flash) {
    ++answers_;
    const bool known = heard_ && now - heard_at_ < remembered_ms && listener_.last().length > 0;
    heard_ = false;
    if (!known) outcome_ = Outcome::nothing;
    else if (listener_.too_alike(listener_.last())) outcome_ = Outcome::alike;
    else outcome_ = Outcome::kept;
    if (outcome_ != Outcome::kept) return;
    size_t place = 0;
    uint32_t newest = 0;
    auto &mistakes = listener_.mistakes();
    for (size_t i = 0; i < mistakes.size(); ++i) {
      newest = std::max(newest, mistakes[i].number);
      if (mistakes[i].number < mistakes[place].number) place = i;
    }
    mistakes[place].sound = listener_.last();
    mistakes[place].number = newest + 1;
    flash.save(mistake_place + place, mistakes[place]);
  }
  template<class Flash> void forget_mistakes(Flash &flash) {
    for (size_t i = 0; i < Listener::most_mistakes; ++i)
      if (listener_.mistakes()[i].number > 0) drop(i, flash);
  }

  // "listens|own|shared|mistakes|paused|answer" for the integration, for example "1|9c1f04a2|-|2|0|3k".
  std::string state(bool listens) const {
    char text[64], own[9], shared[9];
    name(own_, own);
    name(shared_, shared);
    std::snprintf(text, sizeof(text), "%d|%s|%s|%d|%d|%d%c", int(listens), own, shared, listener_.count_mistakes(),
                  int(listener_.paused()), answers_, char(outcome_));
    return text;
  }

 private:
  static constexpr uint32_t remembered_ms = 300000;

  static void name(const Pattern &pattern, char *out) {
    if (pattern.valid()) std::snprintf(out, 9, "%08x", unsigned(mark(pattern)));
    else std::memcpy(out, "-", 2);
  }
  void choose() {
    listener_.use(has_own() ? own_ : shared_);
    heard_ = false;
  }
  template<class Flash> void drop(size_t place, Flash &flash) {
    Mistake &mistake = listener_.mistakes()[place];
    mistake.number = 0;
    flash.save(mistake_place + place, mistake);
  }

  Listener &listener_;
  Pattern own_, shared_;
  bool heard_{false};
  uint32_t heard_at_{0};
  int answers_{0};
  Outcome outcome_{Outcome::none};
};

// ---- Orders of the integration ---------------------------------------------------------------
// "sync,listens,shared,own": whether this device listens, the name of the pattern that it shall have
// from another one or "-", and whether the integration wants the own pattern. A pattern
// travels over the connection of transfer.h, with number 0 to the integration and 1 to the device.
class Courier {
 public:
  void order(const std::string &info, const Memory &memory, uint32_t now) {
    unsigned wanted = 0;
    int listens = 0, own = 0;
    if (std::sscanf(info.c_str(), "sync,%d,-,%d", &listens, &own) != 2) {
      if (std::sscanf(info.c_str(), "sync,%d,%8x,%d", &listens, &wanted, &own) != 3 || wanted == 0) return;
    }
    listens_ = listens != 0;
    wanted_ = wanted;
    send_ = own != 0 && memory.has_own();
    fetch_ = true;
    begun_ = now;
  }
  bool listens() const { return listens_; }
  bool busy() const { return on_the_way_ != 0; }

  // Hardware: carry(number, data, size, expected) starts a transfer, answer() returns 0 while busy,
  // 1 with the answer at received(), otherwise -1, and release().
  template<class Hardware, class Flash> void tick(uint32_t now, Hardware &hw, Memory &memory, Flash &flash) {
    if (on_the_way_ != 0) {
      const int answer = hw.answer();
      if (answer == 0) return;
      if (answer > 0 && on_the_way_ == bringing) {
        auto pattern = std::make_unique<Pattern>();
        std::memcpy(static_cast<void *>(pattern.get()), hw.received(), sizeof(Pattern));
        if (mark(*pattern) == wanted_) memory.share(pattern.get(), flash);
      }
      hw.release();
      on_the_way_ = 0;
      return;
    }
    if (!send_ && !fetch_) return;
    // The integration repeats an order that was not carried out.
    if (now - begun_ > patience_ms) {
      send_ = fetch_ = false;
      return;
    }
    if (fetch_ && wanted_ == memory.shared_mark()) fetch_ = false;
    if (fetch_ && wanted_ == 0) {
      fetch_ = false;
      memory.share(nullptr, flash);
    }
    if (send_) {
      if (!hw.carry(0, reinterpret_cast<const uint8_t *>(&memory.own()), sizeof(Pattern), 1)) return;
      send_ = false;
      on_the_way_ = sending;
    } else if (fetch_) {
      if (!hw.carry(1, nullptr, 0, sizeof(Pattern))) return;
      fetch_ = false;
      on_the_way_ = bringing;
    }
  }

 private:
  static constexpr uint32_t patience_ms = 25000;
  static constexpr int sending = 1, bringing = 2;

  bool listens_{true}, send_{false}, fetch_{false};
  uint32_t wanted_{0}, begun_{0};
  int on_the_way_{0};
};
}  // namespace akudiko_doorbell
