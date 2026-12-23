#pragma once
#include <cmath>
namespace akudiko_lcars {
constexpr int center = 120;
constexpr float pi = 3.14159265358979323846f;
struct Segment {
  float inner, outer, start, end;
  bool contains(int x, int y) const {
    const float dx=x-center, dy=y-center, r2=dx*dx+dy*dy;
    if (r2<inner*inner || r2>outer*outer) return false;
    float a=std::atan2(dy,dx)*180/pi;
    if(a<0) a+=360;
    return start<=end ? a>=start && a<=end : a>=start || a<=end;
  }
  template<class D,class C> void draw(D &d,C color) const {
    for(int y=0;y<240;++y) {
      int begin=-1;
      for(int x=0;x<=240;++x) {
        bool inside=x<240 && contains(x,y);
        if(inside && begin<0) begin=x;
        if(!inside && begin>=0) {d.filled_rectangle(begin,y,x-begin,1,color);begin=-1;}
      }
    }
  }
};
constexpr Segment minus_button{68,90,105,155};
constexpr Segment plus_button{68,90,25,75};
constexpr Segment mic_button{66,87,55,125};
template<class D,class C> void frame(D &d,C orange,C purple,C blue) {
  Segment{98,112,180,250}.draw(d,orange);
  Segment{98,112,145,176}.draw(d,purple);
  Segment{98,112,112,141}.draw(d,blue);
  // Connect the upper arc to a horizontal header with overlapping geometry.
  d.filled_rectangle(82,15,85,14,orange);
  d.filled_circle(167,22,7,orange);
}
}
