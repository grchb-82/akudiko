#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdlib>
#include <string>
#include <vector>

// Appointments of the next seven days, sent by the integration, and what is shown of them.
// One text for each day: "date,weekday,number;from,to,title,place;..." with minutes of the
// day; without minutes the appointment lasts the whole day. "!Text" is a message.
namespace akudiko_calendar {
constexpr int days = 7, events_on_page = 3;
constexpr uint32_t page_ms = 120000;     // back to today without a touch
constexpr int column_left = 59, column_step = 22;

struct Event {
  int from{-1}, to{0};                   // minutes of the day; from < 0 for a whole day
  std::string title, place;
  bool whole_day() const { return from < 0; }
  bool running(int minute) const { return !whole_day() && from <= minute && minute < to; }
};
struct Day {
  std::string date, message;
  int weekday{-1}, total{0};
  std::vector<Event> events;
  bool received{false};
};

inline std::vector<std::string> split(const std::string &text, char separator) {
  std::vector<std::string> parts;
  for (size_t begin = 0; begin <= text.size();) {
    const size_t end = std::min(text.find(separator, begin), text.size());
    parts.push_back(text.substr(begin, end - begin));
    begin = end + 1;
  }
  return parts;
}
inline int number(const std::string &text, int lowest, int highest, int otherwise) {
  char *end = nullptr;
  const long value = std::strtol(text.c_str(), &end, 10);
  return text.empty() || *end != '\0' || value < lowest || value > highest ? otherwise : int(value);
}

inline Day parse_day(const std::string &text) {
  Day day;
  day.received = !text.empty();
  if (text.empty()) return day;
  if (text[0] == '!') {
    day.message = text.substr(1);
    return day;
  }
  const auto parts = split(text, ';');
  const auto head = split(parts[0], ',');
  if (head.size() != 3) return day;
  day.date = head[0];
  day.weekday = number(head[1], 0, 6, -1);
  for (size_t i = 1; i < parts.size(); ++i) {
    const auto fields = split(parts[i], ',');
    if (fields.size() != 4) continue;
    day.events.push_back({number(fields[0], 0, 1440, -1), number(fields[1], 0, 1440, 0), fields[2], fields[3]});
  }
  day.total = std::max(int(day.events.size()), number(head[2], 0, 999, 0));
  return day;
}

// Appointments of today that are not over yet.
inline std::vector<Event> upcoming(const Day &day, int minute) {
  std::vector<Event> result;
  for (const auto &event : day.events)
    if (event.whole_day() || event.to > minute || (event.from == event.to && event.from >= minute)) result.push_back(event);
  // Whole days do not hide the next appointment.
  std::stable_partition(result.begin(), result.end(), [](const Event &event) { return !event.whole_day(); });
  return result;
}

class Pages {
 public:
  std::array<Day, days> list;

  bool week() const { return week_ && day_ < 0; }
  int day() const { return week_ ? std::max(0, day_) : 0; }      // shown day, 0 is today
  bool from_week() const { return week_ && day_ >= 0; }          // opened by tapping a column
  int page(int events) const { return std::min(page_, count(events) - 1); }
  static int count(int events) { return std::max(1, (events + events_on_page - 1) / events_on_page); }

  // Swipe up or down: the pages of today and then the week; a tapped day turns only its own pages.
  void turn(int step, int events, uint32_t now) {
    touched_ = now;
    const int own = count(events);
    if (from_week()) {
      page_ = (page(events) + step + own) % own;
      return;
    }
    const int position = ((week() ? own : page(events)) + step + own + 1) % (own + 1);
    week_ = position == own;
    page_ = week_ ? 0 : position;
  }
  // Button at the bottom left: today, week and back from a tapped day.
  void button(uint32_t now) {
    touched_ = now;
    page_ = 0;
    if (from_week()) day_ = -1;
    else week_ = !week_;
  }
  void tap(int x, int y, uint32_t now) {
    touched_ = now;
    if (!week() || y < 60 || y >= 195 || x < column_left - 6) return;
    day_ = std::min(days - 1, std::max(0, (x - column_left) / column_step));
    page_ = 0;
  }
  void tick(uint32_t now) {
    if ((week_ || page_) && now - touched_ >= page_ms) leave();
  }
  void leave() {
    week_ = false;
    day_ = -1;
    page_ = 0;
  }

 private:
  bool week_{false};
  int day_{-1}, page_{0};
  uint32_t touched_{0};
};
inline Pages pages;
}  // namespace akudiko_calendar
