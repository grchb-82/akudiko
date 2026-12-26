#pragma once

// Open tasks of the children, sent by the integration, and turning their pages.
// Pure parsing without device state. A malformed message yields no tasks.
#include <algorithm>
#include <array>
#include <string>
#include <vector>
#include "learning.h"

namespace akudiko_learning {
constexpr int most_children = 5, tasks_on_page = 3;

struct Task {
  char kind{'h'};                        // l = study session, h = homework, o = overdue
  std::string minutes, subject, activity;
};
// "total;kind,minutes,subject,activity;..." or "!message". Not every task may fit.
struct Tasks {
  bool received{false};                  // older integrations send nothing
  std::string message;
  int total{0};
  std::vector<Task> list;
};

inline Tasks parse_tasks(const std::string &text) {
  Tasks result;
  if (text.empty()) return result;
  if (text[0] == '!') {
    result.received = true;
    result.message = text.substr(1);
    return result;
  }
  const auto parts = split(text, ';');
  if (!parse_number(parts[0], result.total) || result.total < int(parts.size()) - 1) return {};
  for (size_t i = 1; i < parts.size(); ++i) {
    const auto fields = split(parts[i], ',');
    if (fields.size() != 4 || fields[0].size() != 1 || std::string("lho").find(fields[0]) == std::string::npos) return {};
    result.list.push_back({fields[0][0], fields[1], fields[2], fields[3]});
  }
  result.received = true;
  return result;
}

class TaskPages {
 public:
  std::array<Tasks, most_children> children;

  // 0 is the overview of the child, 1 the first page with tasks.
  int shown(int child) const { return shown_ <= count(child) ? shown_ : 0; }
  int count(int child) const {
    if (child < 0 || child >= most_children || !children[child].received) return 0;
    return std::max(1, (int(children[child].list.size()) + tasks_on_page - 1) / tasks_on_page);
  }
  void turn(int child, int step) {
    const int pages = count(child) + 1;
    shown_ = (shown(child) + step + pages) % pages;
  }
  // Another child: stay with the tasks, but start at their first page.
  void child_changed() { shown_ = std::min(shown_, 1); }
  void leave() { shown_ = 0; }

 private:
  int shown_{0};
};
inline TaskPages tasks;
}  // namespace akudiko_learning
