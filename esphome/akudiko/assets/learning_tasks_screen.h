#pragma once
#include "learning_tasks.h"
#include "screens.h"

// Open tasks of one child. Only drawing.
namespace akudiko_screens {
class TasksScreen : public Screen {
 public:
  using Screen::Screen;

  void draw(const akudiko_learning::Page &page, const akudiko_learning::TaskPages &pages) {
    const int child = page.index(), shown = pages.shown(child), count = pages.count(child);
    const auto &tasks = pages.children[child];
    const bool several = page.plan.children.size() > 1, open = !tasks.list.empty();
    frame(standard_palette, "LERNPLAN", clock(), open ? format("%d/%d", shown, count) : reduced ? "" : tasks.message.empty() ? "FERTIG" : "--");
    segment_labels(tasks.message.empty() ? std::to_string(tasks.total).c_str() : "", several ? "WEITER" : "");
    heading(upper(page.plan.children[child].name), open ? "OFFEN" : "HEUTE");
    if (!s_.online) return words("HA OFFLINE");
    if (!tasks.message.empty()) return words(upper(tasks.message));
    if (!open) {
      words("ALLES ERLEDIGT");
      return draw_bar(it_, *color_, 10);
    }
    const size_t first = size_t(shown - 1) * akudiko_learning::tasks_on_page;
    if (ringed) return ring_rows(page.plan.children[child], tasks.list, first, shown - 1, count);
    if (twin_angles) return rows(tasks.list, first);
    for (size_t i = first; i < tasks.list.size() && i < first + akudiko_learning::tasks_on_page; ++i)
      task(78 + int(i - first) * 37, tasks.list[i]);
  }

 private:
  // The ring shows how much of today is done; what is overdue is red.
  void ring_rows(const akudiko_learning::Child &child, const std::vector<akudiko_learning::Task> &tasks, size_t first, int page,
                 int pages) {
    ring_ground();
    if (child.planned > 0) akudiko_ring::value(it_, 0, std::min(360.0f, child.done * 360.0f / child.planned), signal_color);
    centred(52, font_.value, color_->value, child.name);
    for (size_t i = first; i < tasks.size() && i < first + akudiko_learning::tasks_on_page; ++i)
      ring_row(int(i - first), tasks[i].minutes.empty() ? "HA" : tasks[i].minutes, tasks[i].subject, tasks[i].activity,
               tasks[i].kind == 'o');
    ring_pages(page, pages);
  }
  // With two angles: what is overdue is red, and the next task is marked.
  void rows(const std::vector<akudiko_learning::Task> &tasks, size_t first) {
    size_t next = 0;
    while (next < tasks.size() && tasks[next].kind == 'o') ++next;
    for (size_t i = first; i < tasks.size() && i < first + akudiko_learning::tasks_on_page; ++i)
      twin_row(76 + int(i - first) * 38, tasks[i].kind == 'o' ? Mark::late : i == next ? Mark::now : Mark::none,
               upper(tasks[i].subject), upper(tasks[i].activity), tasks[i].minutes.empty() ? "HA" : tasks[i].minutes);
  }
  void task(int y, const akudiko_learning::Task &task) {
    constexpr int height = 33, radius = 7, text_left = 102, available = 112;
    const bool overdue = task.kind == 'o';
    if (reduced) {
      // The minutes stand out if the task is overdue.
      text(60, y + 20, font_.value, overdue ? signal_color : color_->value, TextAlign::BASELINE_LEFT,
           task.minutes.empty() ? "HA" : task.minutes);
      text(94, y + 13, font_.label, color_->value, TextAlign::BASELINE_LEFT, shorten(font_.label, task.subject, available));
      return text(94, y + 29, font_.label, color_->detail, TextAlign::BASELINE_LEFT, shorten(font_.label, task.activity, available));
    }
    const Color color = overdue ? offline : task.kind == 'l' ? color_->primary : color_->accent;
    // Block rounded on the left, followed by a narrow bar
    it_.filled_rectangle(left + radius, y, 31 - radius, height, color);
    it_.filled_rectangle(left, y + radius, radius, height - 2 * radius, color);
    it_.filled_circle(left + radius, y + radius, radius, color);
    it_.filled_circle(left + radius, y + height - radius - 1, radius, color);
    it_.filled_rectangle(94, y, 3, height, color);
    text(88, y + 28, font_.value, ground, TextAlign::BASELINE_RIGHT, task.minutes.empty() ? "HA" : task.minutes, color);
    text(text_left, y + 13, font_.label, color_->value, TextAlign::BASELINE_LEFT, shorten(font_.label, upper(task.subject), available));
    text(text_left, y + 31, font_.label, overdue ? offline : color_->detail, TextAlign::BASELINE_LEFT,
         shorten(font_.label, upper(task.activity), available));
  }
};
}  // namespace akudiko_screens
