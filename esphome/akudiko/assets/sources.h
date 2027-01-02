#pragma once

// Pages of the other DODENA integrations, and the list of their versions. The integration says which
// of them are installed and sends the contents while a page is open. Pure data without device state.
// A malformed message yields an empty result.
#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <string>
#include <vector>
#include "location.h"

namespace akudiko_sources {
using akudiko_location::split;

// Pages in the order of akudiko_lcars::View, each with the letter of its integration.
constexpr int first_page = 13, page_count = 6;
constexpr char letters[page_count + 1] = "kwvzsn";
constexpr const char *titles[page_count] = {"KATHARCH", "WARMWASSER", "VORRAT", "ZIGARIA", "SOMA", "ZYXEL"};
constexpr uint32_t all_pages = ((1u << page_count) - 1) << first_page;
inline bool is_page(int page) { return page >= first_page && page < first_page + page_count; }

struct Entry {
  char letter;
  std::string name, version;
  bool working;
};

// "version of AKUDIKO in Home Assistant|letter;name;version;1 or 0|..."
class Registry {
 public:
  std::string integration;
  std::vector<Entry> list;

  void receive(const std::string &text) {
    integration.clear();
    list.clear();
    const auto parts = split(text, '|');
    if (parts.empty()) return;
    integration = parts[0];
    for (size_t i = 1; i < parts.size(); ++i) {
      const auto fields = split(parts[i], ';');
      if (fields.size() != 4 || fields[0].size() != 1 || fields[1].empty()) return list.clear();
      list.push_back({fields[0][0], fields[1], fields[2], fields[3] == "1"});
    }
  }
  // One bit for every page whose integration is missing.
  uint32_t missing() const {
    uint32_t result = all_pages;
    for (const auto &entry : list)
      for (int i = 0; i < page_count; ++i)
        if (letters[i] == entry.letter) result &= ~(1u << (first_page + i));
    return result;
  }
  // The stored bits hide the usual pages. Those of the integrations are hidden until they are chosen.
  uint32_t hidden(uint32_t stored) const { return (stored ^ all_pages) | missing(); }
};
inline Registry registry;

// Overview of the versions, opened on the about page.
class Overview {
 public:
  static constexpr int rows = 5;
  static constexpr uint32_t idle_time = 30000;
  void open(uint32_t now) {
    open_ = true;
    page_ = 0;
    touched_ = now;
  }
  void close() { open_ = false; }
  bool shown() const { return open_; }
  int pages() const { return int(registry.list.size() + rows - 1) / rows; }
  int page() const { return page_ < pages() ? page_ : 0; }
  void next(uint32_t now) {
    page_ = pages() ? (page() + 1) % pages() : 0;
    touched_ = now;
  }
  bool idle(uint32_t now) const { return open_ && now - touched_ >= idle_time; }

 private:
  bool open_{false};
  int page_{0};
  uint32_t touched_{0};
};
inline Overview overview;

struct Card {
  std::string heading, note, value, unit;
  int percent{-1};
  std::string lines[2][2];     // left and right part of two lines
};

// "head|card|card..." or "!message". The head is empty, "clean", or "modes:number:GREEN,AUTO,..." with the
// number of the present mode or -1, and begins with "*" if the page shows personal values. Fields of a card:
// heading;note;value;unit;percent;line 1;end of line 1;line 2;end of line 2
class Page {
 public:
  static constexpr uint32_t private_time = 30000, decide_time = 10000;

  void receive(int page, const std::string &text, uint32_t now) {
    if (page != page_) clear();
    page_ = page;
    message_.clear();
    cards_.clear();
    modes_.clear();
    cleaning_ = private_ = false;
    received_ = true;
    if (!text.empty() && text[0] == '!') {
      message_ = text.substr(1);
      return;
    }
    auto parts = split(text, '|');
    if (parts.empty()) return;
    std::string head = parts[0];
    if (!head.empty() && head[0] == '*') {
      private_ = true;
      head.erase(0, 1);
    }
    cleaning_ = head == "clean";
    if (head.rfind("modes:", 0) == 0) {
      const auto fields = split(head, ':');
      if (fields.size() == 3) {
        modes_ = split(fields[2], ',');
        current_ = std::atoi(fields[1].c_str());
        if (current_ < -1 || current_ >= int(modes_.size())) modes_.clear();
      }
    }
    for (size_t i = 1; i < parts.size(); ++i) {
      const auto fields = split(parts[i], ';');
      if (fields.size() != 9) return cards_.clear();
      Card card{fields[0], fields[1], fields[2], fields[3]};
      if (!fields[4].empty()) card.percent = std::max(0, std::min(100, std::atoi(fields[4].c_str())));
      for (int k = 0; k < 4; ++k) card.lines[k / 2][k % 2] = fields[5 + k];
      cards_.push_back(card);
    }
    if (!shown_private_ && private_) touched_ = now;
    shown_private_ = private_;
  }
  void open(int page, uint32_t now) {
    if (page != page_) clear();
    page_ = page;
    touched_ = now;
  }
  // Personal values do not stay in the memory.
  void clear() { *this = Page(); }

  int page() const { return page_; }
  bool received() const { return received_; }
  const std::string &message() const { return message_; }
  int count() const { return int(cards_.size()); }
  int index() const { return index_ < count() ? index_ : 0; }
  const Card &card() const { return cards_[index()]; }
  // Personal values are shown for a short time only.
  bool expired(uint32_t now) const { return private_ && now - touched_ >= private_time; }

  // ---- Buttons --------------------------------------------------------------------
  // A cleaning needs a second tap; a mode is chosen with one button and set with the other one.
  const char *footer(uint32_t now) const {
    return count() > 1 ? "WEITER" : cleaning_ ? deciding(now) ? "SICHER?" : "REINIGEN" : modes_.size() > 1 ? "MODUS" : "";
  }
  const char *action(uint32_t now) const { return proposed(now) >= 0 ? "SETZEN" : ""; }
  // Mode that is offered at the moment, or -1.
  int proposed(uint32_t now) const { return deciding(now) && !modes_.empty() && proposal_ != current_ ? proposal_ : -1; }
  const std::string &mode(int index) const { return modes_[index]; }

  // Request for the integration, or an empty text.
  std::string press_footer(uint32_t now) {
    touched_ = now;
    if (count() > 1) {
      index_ = (index() + 1) % count();
      return "";
    }
    if (cleaning_) {
      const bool sure = deciding(now);
      decide_until_ = sure ? 0 : later(now);
      return sure ? "clean" : "";
    }
    if (modes_.size() > 1) {
      proposal_ = ((deciding(now) ? proposal_ : current_) + 1) % int(modes_.size());
      decide_until_ = later(now);
    }
    return "";
  }
  std::string press_action(uint32_t now) {
    touched_ = now;
    const int chosen = proposed(now);
    if (chosen < 0) return "";
    decide_until_ = 0;
    return "mode_" + std::to_string(chosen + 1);
  }

 private:
  static uint32_t later(uint32_t now) { return std::max<uint32_t>(1, now + decide_time); }
  bool deciding(uint32_t now) const { return decide_until_ && int32_t(decide_until_ - now) > 0; }

  int page_{-1}, index_{0}, current_{0}, proposal_{0};
  bool received_{false}, cleaning_{false}, private_{false}, shown_private_{false};
  std::string message_;
  std::vector<Card> cards_;
  std::vector<std::string> modes_;
  uint32_t touched_{0}, decide_until_{0};
};
inline Page page;
}  // namespace akudiko_sources
