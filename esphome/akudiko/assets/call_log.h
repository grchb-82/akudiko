#pragma once
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <string>
#include "call.h"

// Course of a call in one line. Counts packets and pauses only, no speech.
namespace akudiko_call {

struct Counters {
  uint32_t sent{0}, unsent{0}, received{0}, rejected{0};
};

inline const char *reason_name(Reason reason) {
  switch (reason) {
    case Reason::ended: return "Beendet";
    case Reason::declined: return "Abgelehnt";
    case Reason::busy: return "Besetzt";
    case Reason::no_answer: return "Keine Antwort";
    case Reason::lost: return "Verbindung verloren";
    case Reason::interrupted: return "Von einem Alarm unterbrochen";
    default: return "Unbekannt";
  }
}

class CallLog {
 public:
  void begin(uint32_t now) {
    started_ = looped_ = heard_ = now;
    blocked_ = silent_ = 0;
  }
  // Called in every pass; a long pause means that the device itself was blocked.
  void loop(uint32_t now) {
    blocked_ = std::max(blocked_, now - looped_);
    looped_ = now;
  }
  void packet(uint32_t now) {
    silent_ = std::max(silent_, now - heard_);
    heard_ = now;
  }
  std::string report(Reason reason, uint32_t now, const Counters &count, int rssi) {
    packet(now);
    char text[240];
    std::snprintf(text, sizeof(text),
                  "%s nach %u s; Pakete gesendet %u, nicht gesendet %u, empfangen %u, verworfen %u; "
                  "ohne Empfang %u ms, blockiert %u ms; WLAN %d dBm",
                  reason_name(reason), unsigned((now - started_) / 1000), unsigned(count.sent), unsigned(count.unsent),
                  unsigned(count.received), unsigned(count.rejected), unsigned(silent_), unsigned(blocked_), rssi);
    return text;
  }

 private:
  uint32_t started_{0}, looped_{0}, heard_{0};
  uint32_t blocked_{0}, silent_{0};  // longest pauses in ms
};

inline CallLog call_log;

}  // namespace akudiko_call
