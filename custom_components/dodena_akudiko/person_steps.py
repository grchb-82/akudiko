"""Options for persons, calendars, reminders and the night mode."""
import probatio as vol
from homeassistant.helpers import area_registry as ar, selector

from .const import CALENDARS_OPTION, DAYLIGHT_OPTION, NEW_EVENTS_OPTION, PERSONS_OPTION, REMINDERS_OPTION
from .daylight import DEFAULT_LUX
from .family_calendar import CREATE
from .reminders import LEADS, setting
from .voice_code import protect, typed_code


def calendars():
    return selector.EntitySelector(selector.EntitySelectorConfig(domain="calendar", multiple=True))


class PersonSteps:
    """Part of the options flow."""

    async def async_step_person(self, user_input=None):
        """Choose a person who has a beacon."""
        management = self.config_entry.runtime_data.management
        found = {}
        for label, config in self.current.get("beacons", {}).items():
            person = management.presence.person(label) if config.get("consent") else None
            if person:
                found[person] = self.hass.states.get(person).name
        # A person whose beacon was removed can still be deleted here.
        found |= {person: person for person in self.current.get(PERSONS_OPTION, {}) if person not in found}
        if not found:
            return self.async_abort(reason="no_persons")
        if user_input is not None:
            self._person = user_input["person"]
            self._person_name = found[self._person]
            return await self.async_step_person_details()
        return self.async_show_form(step_id="person", data_schema=vol.Schema({
            vol.Required("person"): selector.SelectSelector(selector.SelectSelectorConfig(
                options=[{"value": value, "label": label} for value, label in sorted(found.items(), key=lambda pair: pair[1])],
                mode=selector.SelectSelectorMode.DROPDOWN))}))

    async def async_step_person_details(self, user_input=None):
        options, errors = self.current, {}
        persons = options.setdefault(PERSONS_OPTION, {})
        existing = persons.get(self._person, {})
        private = [area for area in options.get("private_areas", []) if ar.async_get(self.hass).async_get_area(area)]
        if user_input is not None:
            if user_input["remove"]:
                persons.pop(self._person, None)
                return self.async_create_entry(title="", data=options)
            secret = {key: existing[key] for key in ("salt", "hash") if key in existing}
            if entered := (user_input.get("code") or "").strip():
                code = typed_code(entered)
                if code is None or len(set(code.split()[:3])) == 1 or len(set(code.split()[3:])) == 1:
                    errors["code"] = "code_invalid"
                else:
                    secret = await self.hass.async_add_executor_job(protect, code)
            areas = [area for area in user_input.get("areas", []) if area in private]
            if any(set(areas) & set(other.get("areas", [])) for person, other in persons.items() if person != self._person):
                errors["areas"] = "area_owned"
            if not errors:
                persons[self._person] = {**secret, "areas": sorted(areas), "calendars": sorted(user_input.get("calendars", []))}
                return self.async_create_entry(title="", data=options)
        names = {area: ar.async_get(self.hass).async_get_area(area).name for area in private}
        # The stored code is never shown, and an entered one does not return into the form.
        suggested = {key: value for key, value in (user_input or existing).items() if key in ("areas", "calendars")}
        return self.async_show_form(
            step_id="person_details", errors=errors, description_placeholders={
                "person": self._person_name, "state": "✓" if existing.get("hash") else "–"},
            data_schema=self.add_suggested_values_to_schema(vol.Schema({
                vol.Optional("code"): selector.TextSelector(selector.TextSelectorConfig(
                    type=selector.TextSelectorType.PASSWORD, autocomplete="off")),
                vol.Optional("areas"): selector.SelectSelector(selector.SelectSelectorConfig(
                    options=[{"value": area, "label": name} for area, name in sorted(names.items(), key=lambda pair: pair[1])],
                    multiple=True, mode=selector.SelectSelectorMode.DROPDOWN)),
                vol.Optional("calendars"): calendars(),
                vol.Required("remove", default=False): bool,
            }), suggested))

    async def async_step_calendar(self, user_input=None):
        """Calendars that everybody may hear and see."""
        options, errors = self.current, {}
        if user_input is not None:
            target = user_input.get(NEW_EVENTS_OPTION)
            state = self.hass.states.get(target) if target else None
            if target and not (state and int(state.attributes.get("supported_features") or 0) & CREATE):
                errors[NEW_EVENTS_OPTION] = "calendar_read_only"
            elif target and target not in user_input.get(CALENDARS_OPTION, []):
                errors[NEW_EVENTS_OPTION] = "calendar_not_chosen"
            else:
                options[CALENDARS_OPTION] = user_input.get(CALENDARS_OPTION, [])
                options[NEW_EVENTS_OPTION] = target or ""
                return self.async_create_entry(title="", data=options)
        suggested = user_input if user_input is not None else {
            CALENDARS_OPTION: options.get(CALENDARS_OPTION, []), NEW_EVENTS_OPTION: options.get(NEW_EVENTS_OPTION) or None}
        return self.async_show_form(step_id="calendar", errors=errors, data_schema=self.add_suggested_values_to_schema(
            vol.Schema({vol.Optional(CALENDARS_OPTION): calendars(),
                        vol.Optional(NEW_EVENTS_OPTION): selector.EntitySelector(
                            selector.EntitySelectorConfig(domain="calendar"))}), suggested))

    async def async_step_reminder(self, user_input=None):
        """Choose one of the calendars that are used."""
        found = {calendar: state.name for calendar in self.config_entry.runtime_data.management.reminders.sources()
                 if (state := self.hass.states.get(calendar))}
        if not found:
            return self.async_abort(reason="no_calendars")
        if user_input is not None:
            self._calendar = user_input["calendar"]
            return await self.async_step_reminder_details()
        return self.async_show_form(step_id="reminder", data_schema=vol.Schema({
            vol.Required("calendar"): selector.SelectSelector(selector.SelectSelectorConfig(
                options=[{"value": value, "label": label} for value, label in sorted(found.items(), key=lambda pair: pair[1])],
                mode=selector.SelectSelectorMode.DROPDOWN))}))

    async def async_step_reminder_details(self, user_input=None):
        options = self.current
        if user_input is not None:
            options.setdefault(REMINDERS_OPTION, {})[self._calendar] = {
                "lead": int(user_input["lead"]), "evening": user_input["evening"]}
            return self.async_create_entry(title="", data=options)
        lead, evening = setting(options, self._calendar)
        state = self.hass.states.get(self._calendar)
        return self.async_show_form(
            step_id="reminder_details", description_placeholders={"calendar": state.name if state else self._calendar},
            data_schema=vol.Schema({
                vol.Required("lead", default=str(lead)): selector.SelectSelector(selector.SelectSelectorConfig(
                    options=[str(minutes) for minutes in LEADS], translation_key="lead",
                    mode=selector.SelectSelectorMode.DROPDOWN)),
                vol.Required("evening", default=evening): bool,
            }))

    async def async_step_night(self, user_input=None):
        """Brightness that ends the night mode."""
        options = self.current
        if user_input is not None:
            options[DAYLIGHT_OPTION] = int(user_input[DAYLIGHT_OPTION])
            return self.async_create_entry(title="", data=options)
        return self.async_show_form(step_id="night", data_schema=vol.Schema({
            vol.Required(DAYLIGHT_OPTION, default=options.get(DAYLIGHT_OPTION, DEFAULT_LUX)): selector.NumberSelector(
                selector.NumberSelectorConfig(min=20, max=5000, step=10, unit_of_measurement="lx",
                                              mode=selector.NumberSelectorMode.BOX))}))
