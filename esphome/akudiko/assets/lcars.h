#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>

namespace akudiko_lcars {
constexpr int center = 120;
constexpr float pi = 3.14159265358979323846f;
struct Point { int x, y; };
struct Segment {
  float inner, outer, start, end;
  Point label() const {
    const float a = (start + end) * 0.5f * pi / 180;
    const float r = (inner + outer) * 0.5f;
    return {center + int(std::lround(r * std::cos(a))),
            center + int(std::lround(r * std::sin(a)))};
  }
  // All defined arcs span less than 180 degrees. Cross products avoid atan2
  // on every pixel and use exactly the same geometry for touch and rendering.
  bool contains(int x, int y) const {
    return contains(x, y, std::cos(start*pi/180), std::sin(start*pi/180),
                    std::cos(end*pi/180), std::sin(end*pi/180));
  }
  bool contains(int x, int y, float sx, float sy, float ex, float ey) const {
    const float dx=x-center, dy=y-center, r2=dx*dx+dy*dy;
    return r2 >= inner*inner && r2 <= outer*outer &&
           sx*dy-sy*dx >= -0.001f && dx*ey-dy*ex >= -0.001f;
  }
  template<class D,class C> void draw(D &d,C color) const {
    const float sx=std::cos(start*pi/180), sy=std::sin(start*pi/180);
    const float ex=std::cos(end*pi/180), ey=std::sin(end*pi/180);
    const int limit=static_cast<int>(std::ceil(outer));
    for(int y=std::max(0,center-limit);y<=std::min(239,center+limit);++y) {
      int begin=-1;
      const int last=std::min(239,center+limit);
      for(int x=std::max(0,center-limit);x<=last+1;++x) {
        const bool inside=x<=last && contains(x,y,sx,sy,ex,ey);
        if(inside && begin<0) begin=x;
        if(!inside && begin>=0) {d.filled_rectangle(begin,y,x-begin,1,color);begin=-1;}
      }
    }
  }
};
constexpr Segment minus_button{73,98,105,155};
constexpr Segment plus_button{73,98,25,75};
constexpr Segment center_button{75,100,55,125};
constexpr Segment days_button{40,61,55,125};
constexpr Segment alarm_toggle{76,100,80,100};
constexpr Segment secondary_button{73,98,195,245};
constexpr Segment next_button{73,98,295,345};
template<class D,class C> void frame(D &d,C primary,C secondary,C accent) {
  // At 270 degrees the circular band's tangent is horizontal. The bar
  // begins at x=120, exactly at the arc end, with equal thickness.
  Segment{98,113,180,270}.draw(d,primary);
  d.filled_rectangle(120,7,37,16,primary);
  d.filled_circle(157,14,7,primary);
  Segment{98,113,145,176}.draw(d,secondary);
  Segment{98,113,113,141}.draw(d,accent);
}
enum class View { home, climate, microphone, clock_alarm, anchor,
                  voice, authorization, red_alert, yellow_alert, wake_alarm,
                  startup, denied, connection };
inline View view(int page, bool boot, int alert, bool alarm, bool auth, bool denied, int voice,
                 bool connection) {
  if (alert == 2) return View::red_alert;
  if (alert == 1) return View::yellow_alert;
  if (alarm) return View::wake_alarm;
  if (boot) return View::startup;
  if (denied) return View::denied;
  if (auth) return View::authorization;
  if (voice) return View::voice;
  if (connection) return View::connection;
  return static_cast<View>(std::max(0,std::min(4,page)));
}
}
