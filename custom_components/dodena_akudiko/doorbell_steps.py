"""Options for the doorbell: camera, section of its picture, duration and sound; who listens, and who reports in which way."""
import probatio as vol
from homeassistant.data_entry_flow import section
from homeassistant.helpers import device_registry as dr, selector

from . import doorbell_sound
from .const import DOORBELL_OPTION
from .doorbell import settings
from .doorbell_judge import LEAST, REPORTS, reports
from .doorbell_patterns import NOTHING

FIRST = "first"          # the device that has learnt the doorbell first
FORMER = ("reporters", "quiet_picture", "quiet_sound")          # options before 0.7.12, see doorbell_judge.py


def number(lowest: int, highest: int, step: int, unit: str):
    return selector.NumberSelector(selector.NumberSelectorConfig(
        min=lowest, max=highest, step=step, unit_of_measurement=unit, mode=selector.NumberSelectorMode.SLIDER))


class DoorbellSteps:
    """Part of the options flow."""

    async def async_step_doorbell(self, user_input=None):
        options, errors = self.current, {}
        if user_input is not None:
            tone = user_input["tone"]
            if upload := user_input.get("tone_file"):
                tone = doorbell_sound.FILE
                if not await self._doorbell_file(upload):
                    errors["tone_file"] = "tone_file"
            elif tone != doorbell_sound.STANDARD and not await self._doorbell_run(doorbell_sound.load, tone):
                errors["tone"] = "tone_missing"
            if not errors:
                options[DOORBELL_OPTION] = {
                    **options.get(DOORBELL_OPTION, {}), "camera": user_input.get("camera") or "", "keep_open": user_input["keep_open"], "tone": tone,
                    **{key: int(user_input[key]) for key in ("seconds", "x", "y", "zoom")}}
                return self.async_create_entry(title="", data=options)
            user_input.pop("tone_file", None)        # an uploaded file can be read only once
        config = settings(options)
        return self.async_show_form(step_id="doorbell", errors=errors, data_schema=self.add_suggested_values_to_schema(vol.Schema({
            vol.Optional("camera"): selector.EntitySelector(selector.EntitySelectorConfig(domain="camera")),
            vol.Required("seconds", default=config["seconds"]): number(10, 120, 5, "s"),
            vol.Required("x", default=config["x"]): number(0, 100, 5, "%"),
            vol.Required("y", default=config["y"]): number(0, 100, 5, "%"),
            vol.Required("zoom", default=config["zoom"]): number(100, 400, 10, "%"),
            vol.Required("keep_open", default=config["keep_open"]): bool,
            vol.Required("tone", default=config["tone"]): selector.SelectSelector(selector.SelectSelectorConfig(
                options=[doorbell_sound.STANDARD, doorbell_sound.RECORDING, doorbell_sound.FILE], translation_key="doorbell_tone")),
            vol.Optional("tone_file"): selector.FileSelector(selector.FileSelectorConfig(accept="audio/*")),
        }), user_input or ({"camera": config["camera"]} if config["camera"] else {})))

    async def async_step_doorbell_devices(self, user_input=None):
        """Which devices listen, what every one of them does, how many have to hear a ringing, and the quiet time."""
        options, stored = self.current, self.current.get(DOORBELL_OPTION, {})
        pods = list(options.get("pods", {}))
        if not pods:
            return self.async_abort(reason="no_registered_pods")
        names = self._doorbell_names(pods)
        doorbell = self.config_entry.runtime_data.management.doorbell
        await doorbell.patterns.load()
        if user_input is not None:
            listeners = user_input.get("listeners", [])
            chosen = {key: {pod: user_input.get(key, {}).get(names[pod], []) for pod in pods} for key in ("reports", "night_reports")}
            options[DOORBELL_OPTION] = {
                **{key: value for key, value in stored.items() if key not in FORMER}, **chosen,
                # All devices also stand for those that are added later.
                "listeners": None if set(listeners) == set(pods) else listeners,
                "pattern": "" if user_input["pattern"] == FIRST else user_input["pattern"],
                **{key: user_input[key] for key in ("least", "quiet", "quiet_from", "quiet_to", "quiet_least")}}
            return self.async_create_entry(title="", data=options)
        config = settings(options)
        devices = selector.SelectSelector(selector.SelectSelectorConfig(
            options=[{"value": pod, "label": names[pod]} for pod in names],
            multiple=True, mode=selector.SelectSelectorMode.DROPDOWN))
        least = selector.SelectSelector(selector.SelectSelectorConfig(
            options=list(LEAST), translation_key="doorbell_least", mode=selector.SelectSelectorMode.DROPDOWN))
        # The name of a device is the label of its choice.
        tasks = section(vol.Schema({vol.Optional(name): selector.SelectSelector(selector.SelectSelectorConfig(
            options=list(REPORTS), translation_key="doorbell_report", multiple=True, mode=selector.SelectSelectorMode.LIST))
            for name in names.values()}))
        learnt = [pod for pod in pods if pod in doorbell.patterns.learnt]
        automatic = "Automatisch (zuerst angelernt)" if self._german else "Automatic (learnt first)"
        pattern = selector.SelectSelector(selector.SelectSelectorConfig(
            options=[{"value": FIRST, "label": automatic}, *({"value": pod, "label": names[pod]} for pod in learnt)],
            mode=selector.SelectSelectorMode.DROPDOWN))
        return self.async_show_form(
            step_id="doorbell_devices",
            description_placeholders={
                "devices": "\n".join(f"- {names[pod]}: {self._doorbell_state(doorbell.patterns.known(pod))}" for pod in pods),
                "last": "\n".join(self._doorbell_ringing(ringing, names) for ringing in doorbell.judge.last) or "–"},
            data_schema=self.add_suggested_values_to_schema(vol.Schema({
                vol.Optional("listeners"): devices,
                vol.Required("pattern", default=FIRST): pattern,
                vol.Required("least", default="1"): least,
                vol.Required("reports"): tasks,
                vol.Required("quiet", default=False): bool,
                vol.Required("quiet_from", default="22:00:00"): selector.TimeSelector(),
                vol.Required("quiet_to", default="06:00:00"): selector.TimeSelector(),
                vol.Required("quiet_least", default="2"): least,
                vol.Required("night_reports"): tasks,
            }), {
                "listeners": pods if config["listeners"] is None else [pod for pod in config["listeners"] if pod in pods],
                "pattern": config["pattern"] if config["pattern"] in learnt else FIRST,
                **{key: {names[pod]: report for pod, report in reports(stored, pods, at_night).items()}
                   for key, at_night in (("reports", False), ("night_reports", True))},
                **{key: config[key] for key in ("least", "quiet", "quiet_from", "quiet_to", "quiet_least")}}))

    def _doorbell_names(self, pods: list[str]) -> dict[str, str]:
        """Names of the devices in the order of the alphabet; each one only once, because they are labels of fields."""
        registry, result = dr.async_get(self.hass), {}
        found = {pod: (device.name_by_user or device.name or pod) if (device := registry.async_get(pod)) else pod for pod in pods}
        for pod in sorted(pods, key=lambda pod: found[pod].casefold()):
            name, count = found[pod], 2
            while name in result.values():
                name, count = f"{found[pod]} {count}", count + 1
            result[pod] = name
        return result

    @property
    def _german(self) -> bool:
        return self.hass.config.language.startswith("de")

    def _doorbell_state(self, known) -> str:
        """What a device knows of the doorbell. Texts in the form itself cannot be translated by Home Assistant."""
        if known is None:
            return "–"
        german = self._german
        own, shared, none = ("eigenes Muster", "verteilt", "nicht gelernt") if german else ("own pattern", "handed out", "not learnt")
        parts = [own if known.own != NOTHING else shared if known.shared != NOTHING else none]
        if known.mistakes:
            parts.append(f"{known.mistakes} {'Gegenbeispiele' if german else 'counterexamples'}")
        if known.paused:
            parts.append("pausiert" if german else "paused")
        return ", ".join(parts)

    def _doorbell_ringing(self, ringing, names: dict[str, str]) -> str:
        """One of the last ringings: who has heard it, and why it was told or not."""
        german, few = self._german, len(ringing.heard) < ringing.needed
        heard = ", ".join(names.get(pod, "?") + ("" if certain else " (unsicher)" if german else " (unsure)")
                          for pod, certain in ringing.heard.items())
        if ringing.wrong:
            result = "war falsch" if german else "was wrong"
        elif ringing.told:
            result = "gemeldet" if german else "reported"
            if few and ringing.again:
                result += ", zweimal geklingelt" if german else ", rung twice"
        else:
            result = (f"nicht gemeldet, {len(ringing.heard)} von {ringing.needed}" if german else
                      f"not reported, {len(ringing.heard)} of {ringing.needed}")
        return f"- {ringing.when:%d.%m. %H:%M:%S}: {'gehört von' if german else 'heard by'} {heard} – {result}"

    async def _doorbell_run(self, function, *arguments):
        return await self.config_entry.runtime_data.management.wake_word.run(function, *arguments)

    async def _doorbell_file(self, upload: str) -> bool:
        """Convert an uploaded file and keep only the result."""
        from homeassistant.components.ffmpeg import get_ffmpeg_manager
        from homeassistant.components.file_upload import process_uploaded_file

        def read(folder, binary: str) -> bool:
            with process_uploaded_file(self.hass, upload) as path:
                sound = doorbell_sound.convert(binary, path)
            if sound:
                doorbell_sound.store(folder, doorbell_sound.FILE, sound)
            return sound is not None
        try:
            return await self._doorbell_run(read, get_ffmpeg_manager(self.hass).binary)
        except (OSError, ValueError):
            return False
