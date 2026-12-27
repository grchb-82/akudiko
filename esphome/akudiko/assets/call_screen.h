#pragma once
#include "call.h"
#include "screens.h"

// Screen of a voice call. Only drawing and the positions of its buttons.
namespace akudiko_call {
constexpr akudiko_lcars::Box accept_button{58, 137, 76, 50};
constexpr akudiko_lcars::Box decline_button{138, 137, 80, 50};
constexpr akudiko_lcars::Box cancel_button{58, 137, 160, 50};
constexpr akudiko_lcars::Box talk_button{58, 125, 160, 64};
}  // namespace akudiko_call

namespace akudiko_screens {

class CallScreen : public Screen {
 public:
  // live: the microphone has taken over, what is said now is transmitted.
  CallScreen(Display &it, const Fonts &fonts, const State &state, const akudiko_call::Session &call, bool live)
      : Screen(it, fonts, state), call_(call), live_(live) {}

  void draw() {
    using akudiko_call::Phase;
    const bool connected = call_.phase() == Phase::connected;
    frame(standard_palette, "ANRUF", clock(), connected ? "BEENDEN" : "");
    heading(caption());
    words(reduced ? call_.name() : cut(font_.title, upper(call_.name()), right - left));
    if (call_.phase() == Phase::ringing) {
      button(akudiko_call::accept_button, akudiko_lcars::orange, "JA");
      button(akudiko_call::decline_button, akudiko_lcars::purple, "NEIN");
    } else if (call_.phase() == Phase::calling) {
      button(akudiko_call::cancel_button, akudiko_lcars::purple, "ABBRECHEN");
    } else if (connected) {
      button(akudiko_call::talk_button, live_ ? akudiko_lcars::orange : akudiko_lcars::blue,
             live_ ? "JETZT SPRECHEN" : call_.talking() ? "MOMENT ..." : "HALTEN: SPRECHEN");
    }
  }

 private:
  std::string caption() const {
    using akudiko_call::Phase;
    using akudiko_call::Reason;
    switch (call_.phase()) {
      case Phase::calling: return "RUFE";
      case Phase::ringing: return "ANRUF VON";
      case Phase::connected: return call_.interrupted(s_.now_ms) ? "SUCHE VERBINDUNG" : call_.receiving(s_.now_ms) ? "SPRICHT" : "VERBUNDEN MIT";
      default: break;
    }
    switch (call_.reason()) {
      case Reason::declined: return "ABGELEHNT";
      case Reason::busy: return "BESETZT";
      case Reason::no_answer: return "KEINE ANTWORT";
      case Reason::lost: return "VERBINDUNG VERLOREN";
      case Reason::interrupted: return "ABGEBROCHEN";
      default: return "BEENDET";
    }
  }

  const akudiko_call::Session &call_;
  bool live_;
};

}  // namespace akudiko_screens
