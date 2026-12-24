#pragma once
#include <cstdint>
#include <algorithm>
namespace akudiko_alarm {
constexpr int slots=3;
constexpr uint32_t snooze_ms=5*60*1000;
struct Schedule {
  bool enabled;
  int minute;
  int days;  // 0 = once, otherwise Mon=1 through Sun=64
};
inline bool due(Schedule s, int minute, int weekday, int day, int last_day) {
  return s.enabled && s.minute==minute && weekday>=0 && weekday<7 &&
         day>last_day && (s.days==0 || (s.days & (1<<weekday)));
}
struct Runtime {
  int pending=-1;
  bool ringing=false, routed=false, remote=false;
  uint32_t started=0, snooze_at=0, next_tone=0, route_at=0;
  bool snoozed=false;
  void start(int slot,uint32_t now,bool beacon) {
    pending=slot; ringing=!beacon; routed=false; remote=false;
    route_at=now; started=now; next_tone=now; snoozed=false;
  }
  void snooze(uint32_t now) {ringing=false; snoozed=true; snooze_at=now;}
  void stop() {pending=-1; ringing=false; snoozed=false; routed=false; remote=false;}
  void tick(uint32_t now) {
    if (pending>=0 && !ringing && !routed && !snoozed && now-route_at>=5000) {
      ringing=true; started=now; next_tone=now;
    }
    if(snoozed && now-snooze_at>=snooze_ms) {
      ringing=true; snoozed=false; started=now; next_tone=now;
    }
    if(ringing && now-started>=300000U) stop();
  }
  // Share of the configured volume: audible from the start, full after 90 s.
  float progress(uint32_t now) const {return std::min(1.0f,0.25f+0.75f*float(now-started)/90000.0f);}
};
inline Runtime runtime;
}
