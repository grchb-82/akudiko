#pragma once
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>
#include "transfer.h"

// Page "Kamera": which camera is shown, in the frame or on the whole display, and fetching its
// pictures one after the other. Home Assistant sends the names of the cameras and a key as soon
// as the page is open. Drawing and network are elsewhere; nothing is recorded.
namespace akudiko_camera {
enum class Phase { closed, waiting, live, paused, missing, none };

struct Size {
  int width{0}, height{0};
  bool operator==(const Size &other) const { return width == other.width && height == other.height; }
  size_t bytes() const { return size_t(width) * height * 2; }   // RGB565, high byte first
};
constexpr Size whole{240, 240};

class Page {
 public:
  static constexpr uint32_t viewing_ms = 120000;   // without a touch
  static constexpr uint32_t patience_ms = 20000;   // until the first or the next picture

  Phase phase() const { return phase_; }
  bool open() const { return phase_ != Phase::closed; }
  // Home Assistant shall offer the pictures.
  bool wanted() const { return phase_ == Phase::waiting || phase_ == Phase::live || phase_ == Phase::none; }
  bool fetching() const { return waiting_; }
  int index() const { return index_; }
  int count() const { return int(names_.size()); }
  std::string name() const { return index_ < count() ? names_[index_] : "KAMERA"; }
  // The last picture and its size; nullptr until the first one has arrived.
  uint8_t *picture() { return phase_ == Phase::live ? picture_.data() : nullptr; }
  Size size() const { return size_; }
  bool full() const { return phase_ == Phase::live && size_ == whole; }

  // Names from Home Assistant, separated by ";"; empty without a camera.
  void receive(const akudiko_transfer::Target &target, const std::string &names, uint32_t now) {
    if (!open()) return;
    target_ = target;
    names_.clear();
    for (size_t begin = 0; begin < names.size();) {
      const size_t end = std::min(names.find(';', begin), names.size());
      if (end > begin) names_.push_back(names.substr(begin, end - begin));
      begin = end + 1;
    }
    if (names_.empty()) {
      phase_ = Phase::none;
      picture_.release();
    } else if (phase_ == Phase::none) {
      wait(now);
    }
    if (index_ >= count()) index_ = 0;
  }
  // Chosen by voice, also before the page is open.
  void select(int index, uint32_t now) {
    if (index < 0 || index == index_) return;
    index_ = index;
    if (open()) wait(now);
  }
  void touched(uint32_t now) { touched_ = now; }
  void next(uint32_t now) {
    if (count() > 1) select((index_ + 1) % count(), now);
  }
  // Between the frame and the whole display; the old picture stays until the new one is here.
  void toggle(uint32_t now) {
    full_ = !full_;
    number_ = 0;
    next_ = progress_ = now;
  }
  void resume(uint32_t now) { wait(now); }

  // "frame" is the size of the picture within the frame of the present design.
  // Hardware: request(target, content, size, number, expected) starts fetching the picture after that
  // one, answer() returns 0 while busy, 1 with a picture of answer_size() bytes at received(), otherwise -1.
  // True if the display changes. The last target is kept; an outdated key only fails until the next one is here.
  template<class Hardware> bool tick(uint32_t now, bool visible, Size frame, Hardware &hw) {
    bool changed = false;
    if (waiting_) {
      const int answer = hw.answer();
      if (answer == 0) return leave_if(!visible);
      waiting_ = false;
      next_ = now + (answer > 0 ? 0 : 500);
      if (answer > 0 && visible && open()) changed = take(hw.received(), hw.answer_size(), now);
      hw.release();
    }
    if (!visible) return leave_if(true) || changed;
    if (!open()) {
      full_ = false;
      wait(now);
      return true;
    }
    if (!(frame == frame_)) {                 // another design
      frame_ = frame;
      number_ = 0;
    }
    if (phase_ != Phase::waiting && phase_ != Phase::live) return changed;
    if (now - touched_ >= viewing_ms) return stop(Phase::paused);
    if (now - progress_ >= patience_ms) return stop(Phase::missing);
    if (!target_.host.empty() && int32_t(now - next_) >= 0) {
      asked_ = full_ ? whole : frame_;
      asked_index_ = index_;
      const uint8_t content[] = {uint8_t(index_), uint8_t(asked_.width), uint8_t(asked_.height)};
      waiting_ = hw.request(target_, content, sizeof(content), number_, asked_.bytes() + 1);
      if (!waiting_) next_ = now + 200;
    }
    return changed;
  }

 private:
  void wait(uint32_t now) {
    phase_ = Phase::waiting;
    picture_.release();
    number_ = 0;
    next_ = progress_ = touched_ = now;
  }
  bool stop(Phase phase) {
    phase_ = phase;
    picture_.release();
    return true;
  }
  bool leave_if(bool hidden) {
    if (!hidden || !open()) return false;
    stop(Phase::closed);
    return true;
  }
  bool take(const uint8_t *data, size_t size, uint32_t now) {
    const Size wanted = full_ ? whole : frame_;
    if ((phase_ != Phase::waiting && phase_ != Phase::live) || asked_index_ != index_ || !(asked_ == wanted) ||
        size != asked_.bytes() + 1) return false;
    if (picture_.size() != asked_.bytes() && !picture_.reserve(asked_.bytes())) return stop(Phase::missing);
    number_ = data[0];
    std::memcpy(picture_.data(), data + 1, asked_.bytes());
    size_ = asked_;
    phase_ = Phase::live;
    progress_ = now;
    return true;
  }

  Phase phase_{Phase::closed};
  std::vector<std::string> names_;
  akudiko_transfer::Target target_;
  akudiko_transfer::Buffer picture_;
  Size size_, frame_, asked_;
  int index_{0}, asked_index_{0};
  bool full_{false}, waiting_{false};
  uint8_t number_{0};
  uint32_t touched_{0}, progress_{0}, next_{0};
};
inline Page page;
}  // namespace akudiko_camera
