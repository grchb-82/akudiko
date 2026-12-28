#pragma once
#include <array>
#include "battle.h"
#include "screens.h"

// Views of the battle in the three LCARS designs. Only drawing; touches use the usual fields of the frame.
namespace akudiko_screens {

// Target as a small picture with smooth edges, drawn once for every opponent.
class TargetPicture {
 public:
  static constexpr int reach = 36, side = 2 * reach + 1;

  const std::vector<uint8_t> &of(const akudiko_battle::Shape &shape) {
    const std::array<int, 6> key{shape.arms, shape.length, shape.width, shape.hook, shape.ring, shape.turn};
    if (key != key_ || cover_.empty()) {
      key_ = key;
      paint(shape);
    }
    return cover_;
  }
  void forget() { std::vector<uint8_t>().swap(cover_); }

 private:
  struct Point { float x, y; };
  static constexpr float scale = 0.36f;
  static constexpr int fine = 4;      // lines through one pixel

  void paint(const akudiko_battle::Shape &shape) {
    std::vector<float> cover(side * side, 0.0f);
    const float length = -shape.length, width = shape.width, hook = shape.hook;
    // Half of a blade bends to its tip, the other one comes back.
    std::vector<Point> outline{{-8, -14}};
    curve(outline, {-width, length * 0.5f}, {hook, length});
    curve(outline, {hook * 0.3f, length * 0.72f}, {width * 0.5f, length * 0.6f});
    curve(outline, {width, length * 0.38f}, {8, -14});
    for (int arm = 0; arm < shape.arms; ++arm) {
      const float angle = (shape.turn + 360.0f * arm / shape.arms) * float(M_PI) / 180.0f;
      const float along = scale * std::cos(angle), across = scale * std::sin(angle);
      std::vector<Point> blade;
      for (const auto &point : outline)
        blade.push_back({point.x * along - point.y * across + reach + 0.5f, point.x * across + point.y * along + reach + 0.5f});
      fill(cover, blade);
    }
    cover_.resize(side * side);
    for (int y = 0; y < side; ++y)
      for (int x = 0; x < side; ++x) {
        const float distance = std::hypot(float(x - reach), float(y - reach));
        const auto within = [&](float radius) { return std::max(0.0f, std::min(1.0f, radius - distance + 0.5f)); };
        float share = std::max(std::min(1.0f, cover[y * side + x]), within(22 * scale));
        if (shape.ring) share = std::max(share, within((shape.ring + 3.5f) * scale) - within((shape.ring - 3.5f) * scale));
        cover_[y * side + x] = uint8_t(std::lround(255 * share));
      }
  }
  // Adds the covered part of every pixel, line by line between the edges of the outline.
  static void fill(std::vector<float> &cover, const std::vector<Point> &outline) {
    std::vector<float> cuts;
    for (int line = 0; line < side * fine; ++line) {
      const float y = (line + 0.5f) / fine;
      cuts.clear();
      for (size_t i = 0, j = outline.size() - 1; i < outline.size(); j = i++) {
        const Point &a = outline[i], &b = outline[j];
        if ((a.y > y) != (b.y > y)) cuts.push_back(a.x + (b.x - a.x) * (y - a.y) / (b.y - a.y));
      }
      std::sort(cuts.begin(), cuts.end());
      for (size_t i = 0; i + 1 < cuts.size(); i += 2) {
        const float from = std::max(0.0f, cuts[i]), to = std::min(float(side), cuts[i + 1]);
        for (int x = int(from); x < to; ++x)
          cover[line / fine * side + x] += (std::min(to, x + 1.0f) - std::max(from, float(x))) / fine;
      }
    }
  }
  static void curve(std::vector<Point> &line, Point control, Point end) {
    const Point begin = line.back();
    constexpr int parts = 7;
    for (int i = 1; i <= parts; ++i) {
      const float t = float(i) / parts, u = 1 - t;
      line.push_back({u * u * begin.x + 2 * u * t * control.x + t * t * end.x,
                      u * u * begin.y + 2 * u * t * control.y + t * t * end.y});
    }
  }
  std::array<int, 6> key_{};
  std::vector<uint8_t> cover_;
};
inline TargetPicture target_picture;

class BattleScreen : public Screen {
 public:
  using Screen::Screen;
  // Places of the keys; the same fields as in all other views.
  static constexpr const Box &phaser = footer_button, &torpedo = action_button, &shield = mode_button, &course = days_button;

  void draw(const akudiko_battle::Game &game) {
    const auto &step = game.step(s_.now_ms);
    if (game.result_shown(s_.now_ms)) return result(game);
    const bool struck = step.is("ef");
    const std::string name = upper(game.name), mission = format(twin_angles ? "MISSION %d" : "M %d", game.mission);
    const std::string torpedoes = format("TORPEDO %d", game.torpedoes);
    frame(struck ? red_palette : standard_palette, twin_angles ? name : "GEFECHT", mission,
          twin_angles ? "" : torpedoes, "SCHILD");
    segment_labels("KURS", "PHASER");
    if (twin_angles) twin_key(akudiko_twin::second_key, torpedoes, color_->primary);
    if (game.shields) {
      const Box &key = twin_angles ? akudiko_twin::accent : angle::accent;
      key.draw(it_, white);
      text(42, 115, font_.label, ground, TextAlign::BASELINE_RIGHT, "SCHILD", white);
    }
    const std::string kind = akudiko_battle::kind_name(game.kind);
    if (!twin_angles) heading(name, kind);
    scene(game, step);
    gauge(76, "WIR", step.own, color_->accent);
    gauge(124, "ZIEL", step.foe, color_->primary);
    const std::string status = said(flying(game, step) ? "TORPEDO LÄUFT" : akudiko_battle::line_of(step.code));
    text(left, 184, font_.value, color_->value, TextAlign::BASELINE_LEFT, status);
    if (twin_angles && width(font_.value, status) + width(font_.label, kind) + 8 <= right - left)
      text(right, 184, font_.label, color_->detail, TextAlign::BASELINE_RIGHT, kind);
  }

 private:
  static constexpr int cx = 110, cy = 118;
  static constexpr float arrival = 0.6f;       // share of its sound after which our torpedo arrives

  bool flying(const akudiko_battle::Game &game, const akudiko_battle::Step &step) const {
    return step.is("tT") && game.progress(s_.now_ms) < arrival;
  }

  // What the microphone does is more important than the last effect.
  std::string said(const std::string &line) const {
    return s_.voice_phase == 1 ? "ICH HÖRE ZU" : s_.voice_phase == 2 && !akudiko_battle::game.moving(s_.now_ms) ? "MOMENT" : line;
  }
  void line(float x1, float y1, float x2, float y2, float width, Color color) {
    akudiko_smooth::line(it_, x1, y1, x2, y2, width, color, ground);
  }
  void gauge(int y, const char *label, int value, Color color) {
    constexpr int x = 176, height = 40;
    const int lit = (value * height + 50) / 100;
    it_.filled_rectangle(x, y, 5, height - lit, color_->bar_off);
    it_.filled_rectangle(x, y + height - lit, 5, lit, color);
    text(x + 11, y + 13, font_.label, color, TextAlign::BASELINE_LEFT, label);
    text(x + 11, y + 37, font_.value, color_->value, TextAlign::BASELINE_LEFT, format("%d", value));
  }

  void scene(const akudiko_battle::Game &game, const akudiko_battle::Step &step) {
    grid();
    surroundings(game.place);
    const float share = game.progress(s_.now_ms);
    const bool beam = step.is("pP"), torpedo = flying(game, step);
    const int aside = step.is("PT") ? 26 : 0;                     // where a miss ends
    if (beam) shot(58, 164, cx - 3 + aside, cy + 3 - aside), shot(162, 164, cx + 3 + aside, cy + 3 - aside);
    target(game);
    if (step.is("aPTvcxsS") || torpedo) reticle();
    if (torpedo) glow(cx + aside * share / arrival, 166 - (166 - cy + aside) * share / arrival);
    // Their shots come from the target to the lower edge of the panel.
    if (step.is("eg")) shot(cx, cy, cx, 165);
    if (step.is("x")) shot(cx, cy, 158, 164);
    if (step.is("fk")) glow(cx, cy + 44 * share);
    if (step.is("gk")) shield_net();
    if ((step.is("pt") && !torpedo) || step.is("d")) star(cx, cy + 2, 0.32f);
    if (step.is("eg")) star(cx, 160, 0.2f);
  }
  void grid() {
    for (const int radius : {15, 30, 45}) akudiko_smooth::ring(it_, cx, cy, radius, 1, shades.net, ground);
    for (int i = 0; i < 12; ++i) {
      const float x = std::cos(i * float(M_PI) / 6), y = std::sin(i * float(M_PI) / 6);
      line(cx + 15 * x, cy + 15 * y, cx + 45 * x, cy + 45 * y, 1, shades.net);
    }
  }
  void surroundings(akudiko_battle::Place place) {
    using akudiko_battle::Place;
    if (place == Place::asteroids) {
      static constexpr int rocks[][3] = {{62, 88, 7}, {160, 96, 7}, {66, 152, 8}, {156, 150, 6}, {146, 82, 4}, {60, 120, 4}};
      for (const auto &rock : rocks) {
        akudiko_smooth::disc(it_, rock[0], rock[1], rock[2], shades.edge, ground);
        akudiko_smooth::disc(it_, rock[0] - rock[2] * 0.3f, rock[1] + rock[2] * 0.2f, rock[2] * 0.3f, shades.net, shades.edge);
      }
    } else if (place == Place::storm) {
      static constexpr int bolts[][8] = {{58, 82, 70, 96, 62, 104, 74, 116}, {164, 86, 152, 98, 160, 108, 148, 118},
                                         {66, 158, 80, 148, 84, 156, 98, 146}};
      for (const auto &bolt : bolts)
        for (int i = 0; i < 6; i += 2) line(bolt[i], bolt[i + 1], bolt[i + 2], bolt[i + 3], 2, color_->accent);
    } else if (place == Place::nebula) {
      akudiko_smooth::disc(it_, 80, 104, 24, shades.marked, ground);
      akudiko_smooth::disc(it_, 146, 134, 23, shades.marked, ground);
      akudiko_smooth::disc(it_, 116, 90, 15, shades.marked, ground);
    }
  }
  void target(const akudiko_battle::Game &game) {
    const bool cloaked = game.cloaked(s_.now_ms);
    const auto &cover = target_picture.of(game.shape);
    constexpr int reach = TargetPicture::reach, side = TargetPicture::side;
    const Color color = akudiko_smooth::mix(color_->value, ground, cloaked ? 0.25f : 1.0f);
    for (int y = 0; y < side; ++y)
      for (int x = 0; x < side; ++x)
        if (const int share = cover[y * side + x])
          it_.draw_pixel_at(cx - reach + x, cy - reach + y, akudiko_smooth::mix(color, ground, share / 255.0f));
    akudiko_smooth::disc(it_, cx, cy, 4.5f, ground, color);
    if (!cloaked) akudiko_smooth::disc(it_, cx, cy, 2.5f, color_->primary, ground);
  }
  void reticle() {
    constexpr int radius = 38, corner = 10;
    for (const int x : {-1, 1})
      for (const int y : {-1, 1}) {
        line(cx + x * radius, cy + y * radius, cx + x * (radius - corner), cy + y * radius, 2.5f, color_->primary);
        line(cx + x * radius, cy + y * radius, cx + x * radius, cy + y * (radius - corner), 2.5f, color_->primary);
      }
  }
  void shot(float x1, float y1, float x2, float y2) {
    line(x1, y1, x2, y2, 5, color_->primary);
    akudiko_smooth::line(it_, x1, y1, x2, y2, 1.8f, white, color_->primary);
  }
  void glow(float x, float y) {
    akudiko_smooth::disc(it_, x, y, 9, akudiko_smooth::mix(color_->primary, ground, 0.4f), ground);
    akudiko_smooth::disc(it_, x, y, 6, color_->primary, akudiko_smooth::mix(color_->primary, ground, 0.4f));
    akudiko_smooth::disc(it_, x, y, 2.6f, white, color_->primary);
  }
  void star(float x, float y, float scale) {
    static constexpr int rays[][2] = {{0, -44}, {38, -24}, {40, 22}, {0, 46}, {-40, 22}, {-38, -24}, {17, 0}, {-17, 0}};
    for (const auto &ray : rays) line(x, y, x + ray[0] * scale, y + ray[1] * scale, 9 * scale, white);
    akudiko_smooth::disc(it_, x, y, 15 * scale, white, ground);
  }
  void shield_net() {
    for (int column = -3; column <= 3; ++column)
      for (int step = -3; step <= 3; ++step) {
        const float x = 13.5f * column, y = 15.6f * (step + (column % 2 ? 0.5f : 0.0f));
        if (std::hypot(x, y) > 42) continue;
        // Three sides are enough, the neighbours draw the others.
        for (int side = 0; side < 3; ++side) {
          const float a = side * float(M_PI) / 3, b = a + float(M_PI) / 3;
          line(cx + x + 9 * std::cos(a), cy + y + 9 * std::sin(a), cx + x + 9 * std::cos(b), cy + y + 9 * std::sin(b), 1.4f,
               color_->accent);
        }
      }
  }

  void result(const akudiko_battle::Game &game) {
    frame(game.won() ? standard_palette : red_palette, "GEFECHT", clock(), game.won() ? "WEITER" : "NOCHMAL", "");
    segment_labels("", "ENDE");
    const Color back = game.won() ? shades.marked : color_->bar_off;
    it_.filled_rectangle(54, 78, 170, 36, back);
    text(62, 107, font_.title, white, TextAlign::BASELINE_LEFT, game.won() ? "GEWONNEN" : "VERLOREN", back);
    text(56, 133, font_.label, color_->label, TextAlign::BASELINE_LEFT, "PUNKTE");
    text(56, 157, font_.value, color_->value, TextAlign::BASELINE_LEFT, format("%d", game.points));
    text(118, 133, font_.label, color_->label, TextAlign::BASELINE_LEFT, "RANG");
    text(118, 157, font_.value, color_->value, TextAlign::BASELINE_LEFT, upper(game.rank));
    const std::string mission = format("MISSION %d ", game.mission) + (game.won() ? "GESCHAFFT" : "VERLOREN");
    text(56, 182, font_.label, color_->detail, TextAlign::BASELINE_LEFT, said(game.record ? "NEUER REKORD" : mission));
  }
};
}  // namespace akudiko_screens
