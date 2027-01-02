"""DODENA SOMA: health and fitness values of the captain, for nobody else."""
from __future__ import annotations

from ..crew import CAPTAIN
from .page import Card, Page
from .source import Source
from .values import MISSING, amount, duration, number, plain, spoken_number, words

NO_DATA = "SOMA liefert gerade keine aktuellen Werte."
SCORE = ("sensor.fitness_recovery_score_kalibriert", "sensor.fitness_recovery_score", "sensor.sleep_score")
SLEEP, DEEP, REM = ("sensor.total_sleep_duration", "sensor.garmin_connect_deep_sleep", "sensor.garmin_connect_rem_sleep")
# Value in SOMA -> name for the answer. Nothing else is read.
VALUES = {
    SLEEP: "Schlafdauer letzte Nacht", DEEP: "Tiefschlaf", REM: "REM-Schlaf",
    "sensor.garmin_connect_light_sleep": "Leichtschlaf", "sensor.garmin_connect_awake_time": "Wach in der Nacht",
    SCORE[0]: "Persönlicher Schlafwert (0–100)", SCORE[1]: "Persönlicher Schlafwert unkalibriert (0–100)",
    SCORE[2]: "Garmin-Schlafwert (0–100)",
    "sensor.fitness_schlafzielerreichung": "Schlafziel erreicht",
    "sensor.fitness_schlafdauer_mittel_7_tage": "Mittlere Schlafdauer 7 Tage",
    "sensor.garmin_connect_sleep_need": "Schlafbedarf",
    "sensor.fitness_body_battery_persoenlich": "Persönliche Body Battery (0–100)",
    "sensor.body_battery_most_recent": "Garmin Body Battery (0–100)",
    "sensor.resting_heart_rate": "Ruhepuls", "sensor.garmin_connect_hrv_last_night_average": "Herzfrequenzvariabilität",
    "sensor.garmin_connect_durchschnittliche_herzfrequenz_im_schlaf": "Puls im Schlaf",
    "sensor.avg_stress_level": "Mittlerer Stresswert (0–100)",
    "sensor.garmin_connect_training_readiness": "Trainingsbereitschaft (0–100)",
    "sensor.garmin_connect_vo2_max": "VO2max", "sensor.garmin_connect_fitness_age": "Fitnessalter",
    "sensor.total_steps": "Schritte heute", "sensor.total_distance_mtr": "Strecke heute",
    "sensor.active_kilocalories": "Aktive Kalorien heute", "sensor.total_kilocalories": "Verbrauchte Kalorien heute",
    "input_number.tanita_gewicht": "Gewicht", "input_number.tanita_koerperfett": "Körperfett",
    "input_number.tanita_muskelmasse": "Muskelmasse", "input_number.tanita_koerperwasser": "Körperwasser",
    "input_number.tanita_viszeral_fett": "Viszeralfett", "sensor.fitness_rd545_bmi": "BMI",
    "sensor.yazio_kalorien_heute": "Gegessene Kalorien heute", "sensor.yazio_kalorienziel": "Kalorienziel",
    "sensor.yazio_eiweiss_heute": "Eiweiß heute", "sensor.yazio_kohlenhydrate_heute": "Kohlenhydrate heute",
    "sensor.yazio_fett_heute": "Fett heute", "sensor.yazio_wasser_heute": "Getrunken heute",
}


class Soma(Source):
    """The values are read directly from SOMA, so they need not be published as entities for everybody."""
    key = "soma"
    title = "DODENA SOMA"
    topics = "health of the user: sleep, Body Battery, heart rate, steps, weight, nutrition; only of the user himself"
    domain = "dodena_soma"
    ranks = (CAPTAIN,)

    def states(self) -> dict:
        """Current values by their name in SOMA; empty if the last update failed."""
        for entry in self.hass.config_entries.async_entries(self.domain):
            runtime = getattr(entry, "runtime_data", None)
            known = getattr(runtime, "values", None)
            if entry.state.value == "loaded" and getattr(runtime, "last_success", None) and isinstance(known, dict):
                return {key: known[key] for key in VALUES if key in known
                        and str(getattr(known[key], "state", "")) not in MISSING}
        return {}

    @staticmethod
    def spoken(state) -> str:
        unit = (getattr(state, "attributes", None) or {}).get("unit_of_measurement")
        value = number(state.state)
        if value is None:
            return plain(state.state)
        return duration(value) if unit == "min" else amount(value, unit)

    async def read(self, about: str | None = None) -> dict:
        states = self.states()
        if not states:
            return {"say": NO_DATA}
        rows = [{"name": VALUES[key], "value": self.spoken(states[key])} for key in VALUES if key in states]
        wanted = words(about)
        # Only what is needed leaves the house.
        chosen = [row for row in rows if any(word in row["name"].casefold() for word in wanted)]
        return {"facts": chosen or rows}

    async def page(self, pod: str) -> Page:
        """Sleep, energy, movement and weight, one card each."""
        states = self.states()

        def value(*keys: str) -> float | None:
            return next((found for key in keys if key in states and (found := number(states[key].state)) is not None), None)

        def clock(minutes: float) -> str:
            return f"{round(minutes) // 60}:{round(minutes) % 60:02d}"
        cards, score = [], value(*SCORE)
        if night := value(SLEEP):
            lines = tuple((name, clock(part)) for key, name in ((DEEP, "Tiefschlaf"), (REM, "REM")) if (part := value(key)))
            cards.append(Card("Schlaf", clock(night), "Std", "" if score is None else f"{round(score)}/100", score, lines))
        if (battery := value("sensor.fitness_body_battery_persoenlich", "sensor.body_battery_most_recent")) is not None:
            pulse = value("sensor.resting_heart_rate")
            cards.append(Card("Body Battery", str(round(battery)), "%", percent=battery, lines=(("Ruhepuls", str(round(pulse))),) if pulse else ()))
        if (steps := value("sensor.total_steps")) is not None:
            cards.append(Card("Schritte", str(round(steps)), note="heute"))
        if weight := value("input_number.tanita_gewicht"):
            fat = value("input_number.tanita_koerperfett")
            cards.append(Card("Gewicht", spoken_number(weight), "kg", lines=(("Körperfett", f"{spoken_number(fat)} %"),) if fat else ()))
        return Page(tuple(cards))

    async def sleep(self, pod: str) -> str:
        states = self.states()
        minutes = {key: number(states[key].state) for key in (SLEEP, DEEP, REM) if key in states}
        if not minutes.get(SLEEP):
            return NO_DATA if not states else "Für die letzte Nacht liegen keine Schlafdaten vor."
        text = f"Du hast {duration(minutes[SLEEP])} geschlafen"
        parts = [f"{duration(minutes[key])} {name}" for key, name in ((DEEP, "Tiefschlaf"), (REM, "REM-Schlaf"))
                 if minutes.get(key)]
        text += f", davon {' und '.join(parts)}." if parts else "."
        score = next((value for key in SCORE if key in states
                      and (value := number(states[key].state)) is not None), None)
        return text + (f" Dein Schlafwert ist {amount(score, None, 0)} von 100." if score is not None else "")

    async def value(self, pod: str, *keys: str) -> str:
        """One single value, the first one that is known."""
        states = self.states()
        key = next((key for key in keys if key in states), None)
        if key is None:
            return "Dazu liegt in SOMA kein Wert vor." if states else NO_DATA
        return f"{VALUES[key].partition(' (')[0]}: {self.spoken(states[key])}."
