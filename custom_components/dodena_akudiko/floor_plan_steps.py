"""Options for the rooms, walls and anchors of the location display as editable lists."""
import probatio as vol
from homeassistant.helpers import selector

from .building import SHAPE, known_parts, part_selector
from .floor_plan import (POSITION, PlanError, anchor_names, anchor_rows, area_names, limited, read_rooms, read_walls, room_rows,
                         wall_rows, with_anchors)
from .location import DECKS
from .positioning import FLOOR_LOSS_RANGE, floor_loss
from .walls import ENDS, KINDS


def field(kind, required: bool = True) -> selector.ObjectSelectorField:
    return selector.ObjectSelectorField(required=required, selector=kind)


def metres(lowest: float = -1000) -> selector.NumberSelector:
    return selector.NumberSelector(selector.NumberSelectorConfig(
        min=lowest, max=1000, step=0.01, unit_of_measurement="m", mode=selector.NumberSelectorMode.BOX))


def decibels() -> selector.NumberSelector:
    """Loss of a ceiling or a wall."""
    return selector.NumberSelector(selector.NumberSelectorConfig(
        min=FLOOR_LOSS_RANGE[0], max=FLOOR_LOSS_RANGE[1], step=0.5, unit_of_measurement="dB", mode=selector.NumberSelectorMode.BOX))


def share() -> selector.NumberSelector:
    """Height of the tiles as a part of the height of the room."""
    return selector.NumberSelector(selector.NumberSelectorConfig(min=0, max=1, step=0.1, mode=selector.NumberSelectorMode.BOX))


def dropdown(options) -> selector.SelectSelector:
    return selector.SelectSelector(selector.SelectSelectorConfig(options=options, mode=selector.SelectSelectorMode.DROPDOWN))


def editable(key: str, title: str, fields: dict) -> selector.ObjectSelector:
    """List whose rows show their title and the deck."""
    return selector.ObjectSelector(selector.ObjectSelectorConfig(
        multiple=True, label_field=title, description_field="deck", translation_key=key, fields=fields))


def decks() -> selector.SelectSelector:
    return dropdown([selector.SelectOptionDict(value=str(deck), label=f"Deck {deck}") for deck in DECKS])


class FloorPlanSteps:
    """Part of the options flow."""

    async def async_step_room_list(self, user_input=None):
        options, errors, about, names = self.current, {}, {"where": "", "missing": ""}, area_names(self.hass)
        rows = user_input.get("rooms", []) if user_input is not None else room_rows(options, names)
        if user_input is not None:
            try:
                options["rooms"] = limited(read_rooms(rows, names, known_parts(options)))
                return self.async_create_entry(title="", data=options)
            except PlanError as err:
                errors["base"], about = err.key, err.placeholders
        return self.async_show_form(
            step_id="room_list", errors=errors, description_placeholders=about,
            data_schema=self.add_suggested_values_to_schema(vol.Schema({vol.Optional("rooms"): editable("room_list", "area", {
                "area": field(selector.AreaSelector()), "deck": field(decks()), "code": field(selector.TextSelector()),
                **{key: field(metres(0.5 if key in SHAPE[2:] else -1000)) for key in SHAPE},
                "floor_loss": field(decibels(), required=False), "tiles": field(share(), required=False), "part": field(part_selector(options), required=False)})}), {"rooms": rows}))

    async def async_step_wall_list(self, user_input=None):
        """Walls, doors and chimneys between a beacon and the anchors."""
        options, errors, about = self.current, {}, {"where": "", "missing": ""}
        rows = user_input.get("walls", []) if user_input is not None else wall_rows(options)
        if user_input is not None:
            try:
                options["walls"] = read_walls(rows, known_parts(options))
                return self.async_create_entry(title="", data=options)
            except PlanError as err:
                errors["base"], about = err.key, err.placeholders
        kinds = selector.SelectSelector(selector.SelectSelectorConfig(
            options=list(KINDS), translation_key="wall_kind", mode=selector.SelectSelectorMode.DROPDOWN))
        return self.async_show_form(
            step_id="wall_list", errors=errors, description_placeholders=about,
            data_schema=self.add_suggested_values_to_schema(vol.Schema({vol.Optional("walls"): editable("wall_list", "kind", {
                "kind": field(kinds), "deck": field(decks()), **{key: field(metres()) for key in ENDS},
                "loss": field(decibels(), required=False), "part": field(part_selector(options), required=False)})}), {"walls": rows}))

    async def async_step_ceilings(self, user_input=None):
        """How much the ceilings of the house weaken a beacon."""
        options = self.current
        if user_input is not None:
            options["floor_loss"] = user_input["floor_loss"]
            return self.async_create_entry(title="", data=options)
        return self.async_show_form(step_id="ceilings", data_schema=vol.Schema({
            vol.Required("floor_loss", default=floor_loss(options)): decibels()}))

    async def async_step_anchor_list(self, user_input=None):
        options, errors, about = self.current, {}, {"where": "", "missing": ""}
        if not (anchors := anchor_names(self.hass, options)):
            return self.async_abort(reason="no_registered_pods")
        rows = user_input.get("anchors", []) if user_input is not None else anchor_rows(options, anchors)
        if user_input is not None:
            try:
                return self.async_create_entry(title="", data=with_anchors(options, anchors, area_names(self.hass), rows, complete=True))
            except PlanError as err:
                errors["base"], about = err.key, err.placeholders
        return self.async_show_form(
            step_id="anchor_list", errors=errors, description_placeholders=about,
            data_schema=self.add_suggested_values_to_schema(vol.Schema({vol.Optional("anchors"): editable("anchor_list", "anchor", {
                "anchor": field(dropdown([anchor.name for anchor in anchors])), "deck": field(decks(), required=False),
                **{key: field(metres(), required=False) for key in POSITION},
                "rssi_offset": field(selector.NumberSelector(selector.NumberSelectorConfig(
                    min=-30, max=30, step=0.5, unit_of_measurement="dB", mode=selector.NumberSelectorMode.BOX)), required=False),
                "part": field(part_selector(options), required=False)})}),
                {"anchors": rows}))
