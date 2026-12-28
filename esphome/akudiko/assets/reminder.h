#pragma once
#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <string>

// Appointment that was not announced, because nobody is near or night mode is on.
// Sent as "end,time,title,place"; the end is a minute counted from midnight of today and
// can lie on the next day. The clock page shows it until then or until it is touched.
namespace akudiko_reminder {
// Instead of a time: somebody has left a message, "title" is the sender.
constexpr const char *message = "NACHRICHT";

class Note {
 public:
  std::string when, title, place;

  void receive(const std::string &text, int minute_of_day, uint32_t now) {
    dismiss();
    std::string fields[4];
    size_t begin = 0;
    for (int i = 0; i < 4; ++i) {
      const size_t end = i < 3 ? text.find(',', begin) : text.size();
      if (end == std::string::npos) return;
      fields[i] = text.substr(begin, end - begin);
      begin = end + 1;
    }
    const int left = std::atoi(fields[0].c_str()) - std::max(0, minute_of_day);
    if (left <= 0 || left > 2880 || fields[2].empty()) return;
    when = fields[1];
    title = fields[2];
    place = fields[3];
    end_ = now + uint32_t(left) * 60000U;
    active_ = true;
  }
  bool shown(uint32_t now) const { return active_ && int32_t(end_ - now) > 0; }
  int minutes(uint32_t now) const { return shown(now) ? int((end_ - now + 59999U) / 60000U) : 0; }
  void dismiss() { active_ = false; }

 private:
  bool active_{false};
  uint32_t end_{0};
};
inline Note note;
}  // namespace akudiko_reminder
