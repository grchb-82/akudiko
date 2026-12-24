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
// Identifies the minute in which a schedule rang. A schedule set to another time
// rings again on the same day, but never twice in the same minute.
inline int stamp(int year, int day_of_year, int minute) {
  return ((year-2000)*1000+day_of_year)*1440+minute;
}
inline bool due(Schedule s, int minute, int weekday, int now, int last) {
  return s.enabled && s.minute==minute && weekday>=0 && weekday<7 &&
         now!=last && (s.days==0 || (s.days & (1<<weekday)));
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
  // Share of the configured volume: clearly audible from the start, full after 30 s.
  float progress(uint32_t now) const {return std::min(1.0f,0.5f+0.5f*float(now-started)/30000.0f);}
};
inline Runtime runtime;

// Alarm shown on the clock page: the next one, or another active one after tapping.
class Rotation {
 public:
  static constexpr uint32_t return_ms=30000;
  int shown(int count,uint32_t now) {
    count_=count;
    if(index_>=count || now-tapped_>=return_ms) index_=0;
    return index_;
  }
  bool next(uint32_t now) {
    if(count_<2) return false;
    index_=(index_+1)%count_; tapped_=now;
    return true;
  }
 private:
  int count_=0, index_=0;
  uint32_t tapped_=0;
};
inline Rotation rotation;
}
