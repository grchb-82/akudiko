#pragma once
#include "calendar.h"
#include "screens.h"

// Page "Kalender" with the views "Heute", a tapped day and "7 Tage". Only drawing.
namespace akudiko_screens {
class CalendarScreen : public Screen {
 public:
  CalendarScreen(Display &it, const Fonts &fonts, const State &state, const akudiko_calendar::Pages &pages)
      : Screen(it, fonts, state), p_(pages) {}

  void draw() {
    const auto &day = p_.list[p_.day()];
    if (!s_.online || !day.received || !day.message.empty()) {
      head(clock(), "--", "HEUTE");
      heading("KALENDER");
      return words(!s_.online ? "HA OFFLINE" : day.message.empty() ? "KEINE DATEN" : upper(day.message));
    }
    return p_.week() ? week() : agenda(day);
  }

 private:
  int minute() const { return s_.time_valid ? s_.hour * 60 + s_.minute : 0; }
  void head(const std::string &action, const char *highlight, const char *footer) {
    frame(standard_palette, "KALENDER", s_.time_valid ? format("%02d.%02d.", s_.day, s_.month) : "", action);
    segment_labels(highlight, footer);
  }

  // ---- One day -------------------------------------------------------------------
  void agenda(const akudiko_calendar::Day &day) {
    const bool today = p_.day() == 0;
    const auto events = today ? akudiko_calendar::upcoming(day, minute()) : day.events;
    const int count = int(events.size()), page = p_.page(count);
    if (ringed && !events.empty()) return ring_agenda(day, events, page, today);
    head(events.empty() ? clock() : format("%d/%d", page + 1, p_.count(count)), std::to_string(count).c_str(),
         p_.from_week() ? "ZURÜCK" : "HEUTE");
    heading(!today ? long_weekday(day.weekday) : twin_angles ? "KALENDER" : "HEUTE",
            !today ? day.date : count < day.total ? format("%d VON %d", count, day.total) : "");
    if (events.empty()) {
      words(today && day.total ? "ALLES VORBEI" : "KEINE TERMINE");
      return draw_bar(it_, *color_, 0);
    }
    if (twin_angles) return rows(events, page, today);
    bool next_found = false;
    for (int i = 0; i < count; ++i) {
      const auto &event = events[i];
      const bool running = today && event.running(minute()), next = !next_found && !running && !event.whole_day();
      next_found |= next;
      const int row = i - page * akudiko_calendar::events_on_page;
      if (row < 0 || row >= akudiko_calendar::events_on_page) continue;
      entry(78 + row * 37, event, running,
            running ? offline : event.whole_day() ? color_->secondary : next ? color_->primary : color_->accent);
    }
  }
  // Within a ring, which is a dial with twelve hours for the appointments that are still to come.
  void ring_agenda(const akudiko_calendar::Day &day, const std::vector<akudiko_calendar::Event> &events, int page, bool today) {
    using akudiko_calendar::events_on_page;
    const int count = int(events.size());
    ring_ground();
    int next = -1;
    for (int i = 0; i < count && today; ++i) {
      if (events[i].whole_day()) continue;
      if (next < 0 || events[i].running(minute())) next = i;
      if (events[i].running(minute())) break;
    }
    for (int i = count - 1; i >= 0 && today; --i) {
      const auto &event = events[i];
      const int from = std::max(event.from, minute()), to = std::min(event.to, minute() + 720);
      if (event.whole_day() || from >= minute() + 720) continue;
      akudiko_ring::value(it_, from % 720 / 2.0f, std::max(4, to - from) / 2.0f, i == next ? signal_color : akudiko_ring::colours.mark);
    }
    centred(52, font_.value, color_->value, today ? "HEUTE" : spelled(long_weekday(day.weekday)) + ", " + day.date);
    for (int i = page * events_on_page; i < count && i < (page + 1) * events_on_page; ++i) {
      const auto &event = events[i];
      ring_row(i % events_on_page, event.whole_day() ? "TAG" : time(event.from), event.title,
               note(event, today && event.running(minute())), i == next);
    }
    ring_pages(page, p_.count(count));
  }
  // With two angles: what is running now is marked, otherwise the next appointment.
  void rows(const std::vector<akudiko_calendar::Event> &events, int page, bool today) {
    int marked = -1;
    for (int i = 0; i < int(events.size()) && today; ++i) {
      if (events[i].whole_day()) continue;
      if (marked < 0) marked = i;
      if (events[i].running(minute())) {
        marked = i;
        break;
      }
    }
    using akudiko_calendar::events_on_page;
    for (int i = page * events_on_page; i < int(events.size()) && i < (page + 1) * events_on_page; ++i) {
      const auto &event = events[i];
      const std::string span = event.whole_day() ? "GANZTÄGIG" : event.from == event.to ? "UM " + time(event.from)
                                                 : time(event.from) + " BIS " + time(event.to);
      twin_row(76 + i % events_on_page * 38, i == marked ? Mark::now : Mark::none, upper(event.title),
               event.place.empty() ? span : span + ", " + upper(event.place));
    }
  }
  void entry(int y, const akudiko_calendar::Event &event, bool running, Color color) {
    constexpr int height = 33, text_left = 119, available = 95;
    if (reduced) return plain_entry(y, event, running, color == color_->primary);
    block(58, y, 50, height, 7, color);
    it_.filled_rectangle(111, y, 3, height, color);
    text(104, y + 26, font_.value, ground, TextAlign::BASELINE_RIGHT, event.whole_day() ? "TAG" : time(event.from), color);
    text(text_left, y + 13, font_.label, color_->value, TextAlign::BASELINE_LEFT, shorten(font_.label, upper(event.title), available));
    text(text_left, y + 31, font_.label, running ? offline : color_->detail, TextAlign::BASELINE_LEFT,
         shorten(font_.label, note(event, running), available));
  }
  static std::string note(const akudiko_calendar::Event &event, bool running) {
    return running ? "LÄUFT BIS " + time(event.to) : !event.place.empty() ? upper(event.place)
           : event.whole_day() ? "GANZTÄGIG"
           : event.from == event.to ? "UM " + time(event.from) : "BIS " + time(event.to);
  }
  // Without a frame the time of the running or next appointment stands out.
  void plain_entry(int y, const akudiko_calendar::Event &event, bool running, bool next) {
    constexpr int text_left = 108, available = 104;
    text(58, y + 15, font_.value, running || next ? signal_color : color_->value, TextAlign::BASELINE_LEFT,
         event.whole_day() ? "TAG" : time(event.from));
    text(text_left, y + 14, font_.label, color_->value, TextAlign::BASELINE_LEFT, shorten(font_.label, event.title, available));
    text(text_left, y + 29, font_.label, color_->detail, TextAlign::BASELINE_LEFT, shorten(font_.label, note(event, running), available));
  }
  static std::string time(int minute) { return format("%02d:%02d", minute / 60 % 24, minute % 60); }

  // ---- Seven days ----------------------------------------------------------------
  void week() {
    using akudiko_calendar::days;
    constexpr int base = 146, most = 5, width = 19;
    int total = 0;
    for (const auto &day : p_.list) total += day.total;
    head(clock(), "7 T", "WOCHE");
    heading("7 TAGE", total == 1 ? "1 TERMIN" : format("%d TERMINE", total));
    for (int i = 0; i < days; ++i) {
      const auto &day = p_.list[i];
      const int x = akudiko_calendar::column_left + i * akudiko_calendar::column_step;
      const Color color = i == 0 ? color_->primary : day.weekday >= 5 ? color_->secondary : color_->accent;
      const int shown = std::min(most, day.total);
      if (reduced) {
        plain_day(x + 9, day, shown, i == 0);
        continue;
      }
      if (!shown) it_.filled_rectangle(x, base - 3, width, 3, color_->bar_off);
      for (int k = 0; k < shown; ++k)
        it_.filled_rectangle(x, base - 11 - k * 13, width, 11,
                             k < int(day.events.size()) && day.events[k].whole_day() ? color_->highlight : color);
      block(x, 151, width, 22, 5, color);
      text(x + 9, 168, font_.label, ground, TextAlign::BASELINE_CENTER,
           std::to_string(akudiko_calendar::number(day.date.substr(0, 2), 1, 31, 0)), color);
      text(x + 9, 190, font_.label, i == 0 ? color_->value : color_->detail, TextAlign::BASELINE_CENTER,
           weekday_name(day.weekday));
    }
  }

  // One dot for each appointment above the date.
  void plain_day(int x, const akudiko_calendar::Day &day, int count, bool today) {
    for (int k = 0; k < count; ++k) disc(x, 138 - k * 13, 4.5f, today ? signal_color : color_->value);
    text(x, 168, font_.label, today ? signal_color : color_->value, TextAlign::BASELINE_CENTER,
         std::to_string(akudiko_calendar::number(day.date.substr(0, 2), 1, 31, 0)));
    text(x, 188, font_.label, color_->detail, TextAlign::BASELINE_CENTER, weekday_name(day.weekday));
  }

  // Rounded on the left.
  void block(int x, int y, int width, int height, int radius, Color color) {
    it_.filled_rectangle(x + radius, y, width - radius, height, color);
    it_.filled_rectangle(x, y + radius, radius, height - 2 * radius, color);
    it_.filled_circle(x + radius, y + radius, radius, color);
    it_.filled_circle(x + radius, y + height - radius - 1, radius, color);
  }
  const akudiko_calendar::Pages &p_;
};
}  // namespace akudiko_screens
