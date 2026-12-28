#pragma once
#include <array>
#include "battle.h"
#include "battle_effects.h"
#include "battle_fleet.h"
#include "screens.h"

// Views of the battle in the three LCARS designs. Only drawing; touches use the usual fields of the frame.
namespace akudiko_screens {

inline akudiko_ship::Hangar hangar;
inline akudiko_ship::Drawing ship_drawing;

class BattleScreen : public Screen {
 public:
  using Screen::Screen;
  // Places of the keys; the same fields as in all other views.
  static constexpr const Box &phaser = footer_button, &torpedo = action_button, &shield = mode_button, &course = days_button;

  void draw(const akudiko_battle::Game &game) {
    const auto &step = game.step(s_.now_ms);
    if (game.result_shown(s_.now_ms)) return result(game);
    const bool struck = step.is("efz");
    const std::string name = upper(game.name), people = upper(game.people), mission = format("M %d", game.mission);
    const std::string torpedoes = format("TORPEDO %d", game.torpedoes);
    frame(struck ? red_palette : standard_palette, twin_angles ? name : "GEFECHT", twin_angles ? people : mission,
          twin_angles ? "" : torpedoes, "");
    segment_labels("KURS", "PHASER");
    if (twin_angles) twin_key(akudiko_twin::second_key, torpedoes, color_->primary);
    shield_key(game, step);
    if (!twin_angles) heading(name, people);
    scene(game, step);
    gauge(76, "WIR", step.own, color_->accent);
    gauge(124, "ZIEL", step.foe, color_->primary);
    const std::string status = said(game.moving(s_.now_ms) ? flying(game, step) ? "TORPEDO LÄUFT" : akudiko_battle::line_of(step.code)
                                                           : outlook(game));
    text(left, 184, font_.value, color_->value, TextAlign::BASELINE_LEFT, status);
    if (twin_angles && width(font_.value, status) + width(font_.label, mission) + 8 <= right - left)
      text(right, 184, font_.label, color_->detail, TextAlign::BASELINE_RIGHT, mission);
  }

 private:
  static constexpr int cx = 110, cy = 118;
  static constexpr float arrival = 0.6f;       // share of its sound after which a torpedo arrives

  bool flying(const akudiko_battle::Game &game, const akudiko_battle::Step &step) const {
    return step.is("tT") && game.progress(s_.now_ms) < arrival;
  }
  // Between the turns: how good the lock is, and by turns what the opponent is up to.
  std::string outlook(const akudiko_battle::Game &game) const {
    using akudiko_battle::Plan;
    if (game.plan != Plan::cruise && s_.now_ms / 2500 % 2) return game.plan == Plan::attack ? "GREIFT AN" : "WILL FLIEHEN";
    return format("ERFASSUNG %d %%", game.lock());
  }
  // White while the shields are up, grey without any energy.
  void shield_key(const akudiko_battle::Game &game, const akudiko_battle::Step &step) {
    const Box &key = twin_angles ? akudiko_twin::accent : angle::accent;
    const Color back = !step.own_shield ? inactive : game.shields ? white : color_->accent;
    key.draw(it_, back);
    text(44, 108, font_.label, ground, TextAlign::BASELINE_RIGHT, "SCHILDE", back);
    text(44, 124, font_.label, ground, TextAlign::BASELINE_RIGHT, format("%d %%", step.own_shield), back);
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
    const Color tone = akudiko_weapons::color_of(game.color);
    const float share = game.progress(s_.now_ms);
    const bool moving = game.moving(s_.now_ms), active = moving || step.is("a");
    surroundings(game.place);
    globe(game, false);
    foe_shield(step, active && step.is("y") && int(share * 6) % 2 == 0);
    ship(game, step, share, moving);
    globe(game, true);
    reticle(game);
    if (!moving) return;
    if (step.is("pP")) our_beam(share, step.is("P"));
    if (step.is("tT")) our_torpedo(share, step.is("T"));
    if (step.is("egx")) their_beam(share, tone, step.is("x"), step.is("g"));
    if (step.is("fk")) their_torpedo(share, tone, step.is("k"));
    if (step.is("d")) akudiko_weapons::impact(it_, cx + 6, cy + 4, 6, color_->primary, share, ground);
    if (step.is("i")) line(cx - 42, cy - 40 + 80 * share, cx + 42, cy - 40 + 80 * share, 2, white);
  }
  // Our beam runs away from us, theirs comes from the ship to the lower edge.
  void our_beam(float share, bool misses) {
    const float end = misses ? 34 : 0;
    ray({cx + 14, 151, 3.4f}, {cx + end, cy - end * 0.8f, 1.2f}, share, akudiko_weapons::our_phaser, misses ? 0 : 4.5f);
  }
  void their_beam(float share, Color tone, bool misses, bool shielded) {
    ray({cx, cy, 1.2f}, {cx - (misses ? 46.0f : 20.0f), misses ? 146.0f : 150.0f, 3.4f}, share, tone, misses ? 0 : 5.5f);
    if (shielded && share > 0.25f) shield_flare(cx - 20, 150);
  }
  struct Stop { float x, y, size; };
  static Stop between(const Stop &from, const Stop &to, float share) {
    return {from.x + (to.x - from.x) * share, from.y + (to.y - from.y) * share, from.size + (to.size - from.size) * share};
  }
  void ray(const Stop &from, const Stop &to, float share, Color tone, float hit) {
    const float head = std::min(1.0f, share * 4), tail = std::max(0.0f, share * 4 - 3), pulse = 1 + 0.15f * std::sin(share * 40);
    const Stop a = between(from, to, tail), b = between(from, to, head);
    akudiko_weapons::beam(it_, a.x, a.y, a.size * pulse, b.x, b.y, b.size * pulse, tone);
    if (head >= 1 && hit > 0) akudiko_weapons::impact(it_, to.x, to.y, hit * pulse, tone, share, ground);
  }
  void our_torpedo(float share, bool misses) {
    const Color tone = akudiko_weapons::our_torpedo;
    const float end = misses ? 38 : 0;
    if (share < arrival) return flight({cx + 16, 149, 9}, {cx + end, cy - end * 0.8f, misses ? 2.0f : 3.5f}, share / arrival, tone);
    if (!misses) burst(cx, cy, (share - arrival) / (1 - arrival), tone);
  }
  void their_torpedo(float share, Color tone, bool shielded) {
    if (share < arrival) return flight({cx, cy, 3}, {cx - 14, 146, 9}, share / arrival, tone);
    burst(cx - 14, 146, (share - arrival) / (1 - arrival), tone);
    if (shielded) shield_flare(cx - 14, 146);
  }
  // Quick at the beginning, with a short trail
  void flight(const Stop &from, const Stop &to, float share, Color tone) {
    const auto at = [&](float part) { return between(from, to, 1 - (1 - part) * (1 - part)); };
    for (int i = 3; i > 0; --i) {
      if (share <= i * 0.05f) continue;
      const Stop trail = at(share - i * 0.05f);
      akudiko_smooth::disc(it_, trail.x, trail.y, trail.size * (0.8f - i * 0.15f), akudiko_smooth::mix(tone, ground, 0.75f - i * 0.12f), ground);
    }
    const Stop now = at(share);
    akudiko_weapons::torpedo(it_, now.x, now.y, now.size, share * 9, tone);
  }
  void burst(float x, float y, float share, Color tone) {
    akudiko_weapons::impact(it_, x, y, 11, tone, share, ground);
    akudiko_weapons::torpedo(it_, x, y, 11 - 6 * share, 1.2f, tone);
  }
  // Our shields light up where they were hit.
  void shield_flare(float x, float y) {
    for (int ring = 0; ring < 2; ++ring)
      for (int i = -3; i < 3; ++i) {
        const float a = i * 0.24f + 0.04f, b = a + 0.16f, radius = 17 + ring * 5;
        line(x + radius * std::sin(a), y - radius * std::cos(a), x + radius * std::sin(b), y - radius * std::cos(b), 2,
             ring ? color_->accent : white);
      }
  }
  // A globe of lines around the ship; only its equator lies in front of it.
  void globe(const akudiko_battle::Game &game, bool front) {
    constexpr float radius = 41, sin_pitch = 0.3894f, cos_pitch = 0.9211f, step = float(M_PI) / 12;
    const auto stroke = [&](float lat1, float lon1, float lat2, float lon2, Color color) {
      const auto at = [&](float lat, float lon) {
        const float x = std::cos(lat) * std::cos(lon), depth = std::cos(lat) * std::sin(lon), z = std::sin(lat);
        return akudiko_ship::Point{cx + radius * x, cy + 1 + radius * (depth * sin_pitch - z * cos_pitch), depth * cos_pitch + z * sin_pitch};
      };
      const auto a = at(lat1, lon1), b = at(lat2, lon2);
      if ((a.z + b.z > 0) == front)
        it_.line(int(std::lround(a.x)), int(std::lround(a.y)), int(std::lround(b.x)), int(std::lround(b.y)), color);
    };
    if (!front) {
      for (int meridian = 0; meridian < 12; ++meridian) {
        const float longitude = game.yaw() + meridian * 2 * step;
        for (int i = -6; i < 6; ++i) stroke(i * step, longitude, (i + 1) * step, longitude, shades.net);
      }
      akudiko_smooth::ring(it_, cx, cy + 1, radius, 1.4f, shades.edge, ground);
    }
    for (int parallel = front ? 0 : -2; parallel <= (front ? 0 : 2); ++parallel)
      for (int i = 0; i < 24; ++i)
        stroke(parallel * 2 * step, i * step, parallel * 2 * step, (i + 1) * step, parallel ? shades.net : shades.edge);
  }
  // The shields of the target around the globe, from the top to both sides
  void foe_shield(const akudiko_battle::Step &step, bool flash) {
    const int lit = (step.foe_shield * 24 + 50) / 100;
    for (int i = 0; i < 48; ++i) {
      const float a = (i + 0.12f) * float(M_PI) / 24, b = (i + 0.88f) * float(M_PI) / 24;
      const Color color = flash ? white : std::min(i, 47 - i) < lit ? color_->accent : color_->bar_off;
      line(cx + 46 * std::sin(a), cy + 1 - 46 * std::cos(a), cx + 46 * std::sin(b), cy + 1 - 46 * std::cos(b), 3, color);
    }
  }
  void ship(const akudiko_battle::Game &game, const akudiko_battle::Step &step, float share, bool moving) {
    const bool cloaked = game.cloaked(s_.now_ms), cloaking = moving && step.is("c");
    akudiko_ship::Motion motion;
    motion.wings = std::round(game.wings() * 20) / 20;
    motion.fold = cloaking ? std::min(1.0f, share * 2) : cloaked ? 1 : 0;
    motion.twist = moving && step.is("u") ? share : 0;
    motion.damaged = game.damaged;
    const auto &body = hangar.ship(game, motion);
    // While the crescent closes it is still to be seen.
    const bool solid = !cloaked || (cloaking && share < 0.5f);
    const Color bright = color_->value;
    const bool blinks = s_.now_ms / 600 % 2;
    const akudiko_ship::Look look{bright, akudiko_smooth::mix(bright, ground, 0.24f), shades.net, color_->primary, shades.front, color_->accent,
                                  blinks ? color_->primary : color_->accent};
    const float away = moving && step.is("o") ? 1 - 0.85f * share : 1;
    ship_drawing.draw(it_, body, game.yaw(), game.roll(), cx, cy, game.shape.size * away / body.reach, look, solid,
                      cloaked ? 0 : std::max(0.0f, std::min(1.0f, (70 - game.lock()) / 60.0f)), s_.now_ms / 150);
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
  // Close and calm with a good lock, wide and restless with a bad one
  void reticle(const akudiko_battle::Game &game) {
    const int lock = game.lock(), corner = 10;
    const bool restless = lock < 50;
    const float radius = 38 + (100 - lock) * 0.05f, x0 = cx + (restless ? 3 * std::sin(s_.now_ms * 0.013f) : 0),
                y0 = cy + (restless ? 3 * std::sin(s_.now_ms * 0.017f) : 0);
    const Color color = lock < 30 ? color_->bar_off : color_->primary;
    for (const int x : {-1, 1})
      for (const int y : {-1, 1}) {
        line(x0 + x * radius, y0 + y * radius, x0 + x * (radius - corner), y0 + y * radius, 2.5f, color);
        line(x0 + x * radius, y0 + y * radius, x0 + x * radius, y0 + y * (radius - corner), 2.5f, color);
      }
  }

  void result(const akudiko_battle::Game &game) {
    const bool lost = game.lost();
    frame(lost ? red_palette : standard_palette, "GEFECHT", clock(), lost ? "NOCHMAL" : "WEITER", "");
    segment_labels("", "ENDE");
    const Color back = lost ? color_->bar_off : shades.marked;
    it_.filled_rectangle(54, 78, 170, 36, back);
    text(62, 107, font_.title, white, TextAlign::BASELINE_LEFT, lost ? "VERLOREN" : game.escaped() ? "ENTKOMMEN" : "GEWONNEN", back);
    text(56, 133, font_.label, color_->label, TextAlign::BASELINE_LEFT, "PUNKTE");
    text(56, 157, font_.value, color_->value, TextAlign::BASELINE_LEFT, format("%d", game.points));
    text(118, 133, font_.label, color_->label, TextAlign::BASELINE_LEFT, "RANG");
    text(118, 157, font_.value, color_->value, TextAlign::BASELINE_LEFT, upper(game.rank));
    const std::string mission = format("MISSION %d ", game.mission) + (lost ? "VERLOREN" : game.escaped() ? "ÜBERSTANDEN" : "GESCHAFFT");
    text(56, 182, font_.label, color_->detail, TextAlign::BASELINE_LEFT, said(game.record ? "NEUER REKORD" : mission));
  }
};
}  // namespace akudiko_screens
