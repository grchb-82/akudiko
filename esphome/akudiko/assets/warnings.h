#pragma once

// Official warnings sent by the integration. Pure parsing without device state.
// A malformed message yields an empty result, never a partly filled one.
#include <cstdint>
#include <cstdlib>
#include <string>
#include <vector>
#include "location.h"

namespace akudiko_warnings {
using akudiko_location::split;

enum class Severity { extreme, severe, moderate, minor, unknown };  // transferred as e, s, m, i, u
struct Warning {
  Severity severity{Severity::unknown};
  std::string until, sender, headline;
};
// "total|severity;until;sender;headline|..." with at most three warnings,
// "0" without a warning or "!message" if there is nothing to show.
struct Warnings {
  std::string message;
  bool valid{false};
  int total{0};
  std::vector<Warning> list;
};
constexpr size_t max_warnings = 3;

inline Warnings parse(const std::string &text) {
  Warnings result;
  if (text.empty()) return result;
  if (text[0] == '!') {
    result.message = text.substr(1);
    return result;
  }
  const auto parts = split(text, '|');
  char *end = nullptr;
  const long total = std::strtol(parts[0].c_str(), &end, 10);
  if (parts[0].empty() || *end || total < 0 || total > 99) return {};
  if (parts.size() - 1 > max_warnings || long(parts.size()) - 1 > total || (total && parts.size() == 1)) return {};
  for (size_t i = 1; i < parts.size(); ++i) {
    const auto fields = split(parts[i], ';');
    static const std::string letters = "esmiu";
    if (fields.size() != 4 || fields[0].size() != 1 || letters.find(fields[0]) == std::string::npos) return {};
    result.list.push_back({static_cast<Severity>(letters.find(fields[0])), fields[1], fields[2], fields[3]});
  }
  result.total = int(total);
  result.valid = true;
  return result;
}

struct Page {
  Warnings warnings;
  size_t index{0};
  bool popup{false};  // opened by a new warning, not by the user

  void receive(const std::string &text) {
    warnings = parse(text);
    if (index >= warnings.list.size()) index = 0;
  }
  void next() { index = warnings.list.empty() ? 0 : (index + 1) % warnings.list.size(); }
  void announce() {
    index = 0;
    popup = true;
  }
};
inline Page page;
}  // namespace akudiko_warnings
