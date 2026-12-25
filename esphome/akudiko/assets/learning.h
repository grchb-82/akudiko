#pragma once

// Learning plan of the children, sent by the integration. Pure parsing without
// device state. A malformed message yields an empty result.
#include <cstdlib>
#include <string>
#include <vector>
#include "location.h"

namespace akudiko_learning {
using akudiko_location::split;

struct Child {
  std::string name;
  int planned{-1}, done{-1}, open{-1};  // minutes today and open tasks, -1 = unknown
  std::string next;                     // date of the next session
  std::string subject;                  // next exam
  int days{-1};                         // days until then
};
// "nearest|name;planned;done;open;next;subject;days|..." with the number of the
// child next to the device or "-", or "!message" if there is nothing to show.
struct Plan {
  std::string message;
  std::vector<Child> children;
  int nearest{-1};
};

inline bool parse_number(const std::string &text, int &number) {
  number = -1;
  if (text.empty()) return true;
  char *end = nullptr;
  const long value = std::strtol(text.c_str(), &end, 10);
  if (*end || value < 0 || value > 9999) return false;
  number = int(value);
  return true;
}

inline Plan parse(const std::string &text) {
  Plan result;
  if (text.empty()) return result;
  if (text[0] == '!') {
    result.message = text.substr(1);
    return result;
  }
  const auto parts = split(text, '|');
  for (size_t i = 1; i < parts.size(); ++i) {
    const auto fields = split(parts[i], ';');
    Child child;
    if (fields.size() != 7 || fields[0].empty() || !parse_number(fields[1], child.planned) ||
        !parse_number(fields[2], child.done) || !parse_number(fields[3], child.open) ||
        !parse_number(fields[6], child.days)) return {};
    child.name = fields[0];
    child.next = fields[4];
    child.subject = fields[5];
    result.children.push_back(child);
  }
  if (parts[0] != "-" && (!parse_number(parts[0], result.nearest) || result.nearest < 0 ||
                          result.nearest >= int(result.children.size()))) return {};
  return result;
}

class Page {
 public:
  Plan plan;

  // The child chosen by touch, otherwise the one next to the device.
  int index() const {
    const int wanted = chosen_ >= 0 ? chosen_ : plan.nearest;
    return wanted >= 0 && wanted < int(plan.children.size()) ? wanted : 0;
  }
  void next() { chosen_ = plan.children.empty() ? -1 : (index() + 1) % int(plan.children.size()); }
  void left() { chosen_ = -1; }

 private:
  int chosen_{-1};
};
inline Page page;
}  // namespace akudiko_learning
