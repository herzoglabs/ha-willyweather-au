"""Config flow: API key + suburb/postcode search, reauth and options."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_API_KEY
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    Location,
    WillyWeatherAccessError,
    WillyWeatherAuthError,
    WillyWeatherClient,
    WillyWeatherConnectionError,
    WillyWeatherError,
    WillyWeatherRateLimitError,
)
from .const import (
    CONF_FORECAST_INTERVAL,
    CONF_FORECAST_SENSOR_DAYS,
    CONF_FORECAST_SENSORS,
    CONF_INCLUDE_REGION_PRECIS,
    CONF_INCLUDE_SWELL,
    CONF_INCLUDE_TIDES,
    CONF_INCLUDE_UV,
    CONF_INCLUDE_WARNINGS,
    CONF_INCLUDE_WIND,
    CONF_LOCATION_ID,
    CONF_LOCATION_NAME,
    CONF_OBSERVATION_INTERVAL,
    CONF_QUERY,
    CONF_QUIET_END,
    CONF_QUIET_HOURS,
    CONF_QUIET_START,
    CONF_WARNING_TYPES,
    CONF_WARNINGS_INTERVAL,
    DEFAULT_FORECAST_INTERVAL,
    DEFAULT_FORECAST_SENSOR_DAYS,
    DEFAULT_FORECAST_SENSORS,
    DEFAULT_OBSERVATION_INTERVAL,
    DEFAULT_OPTIONAL,
    DEFAULT_QUIET_END,
    DEFAULT_QUIET_HOURS,
    DEFAULT_QUIET_START,
    DEFAULT_WARNING_TYPES,
    DEFAULT_WARNINGS_INTERVAL,
    DOMAIN,
    FORECAST_DAYS,
    FORECAST_SENSOR_LABELS,
    MAX_INTERVAL,
    MIN_FORECAST_INTERVAL,
    MIN_OBSERVATION_INTERVAL,
    MIN_WARNINGS_INTERVAL,
    WARNING_TYPES,
)
from .estimate import describe
from .redact import get_logger

_LOGGER = get_logger(__name__)

API_INFO_URL = "https://www.willyweather.com.au/info/api.html"

API_KEY_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def _error_key(err: WillyWeatherError) -> str:
    if isinstance(err, WillyWeatherAuthError):
        return "invalid_auth"
    if isinstance(err, WillyWeatherAccessError):
        return "access_denied"
    if isinstance(err, WillyWeatherRateLimitError):
        return "rate_limited"
    if isinstance(err, WillyWeatherConnectionError):
        return "cannot_connect"
    return "unknown"


class WillyWeatherConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle setup of a WillyWeather location."""

    VERSION = 2  # entries are already stored at version 2; do not lower this

    def __init__(self) -> None:
        self._api_key = ""
        self._results: dict[str, Location] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the API key and a suburb or postcode to search for."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._api_key = user_input[CONF_API_KEY].strip()
            try:
                client = WillyWeatherClient(async_get_clientsession(self.hass), self._api_key)
                results = await client.async_search(user_input[CONF_QUERY])
            except WillyWeatherError as err:
                errors["base"] = _error_key(err)
            except Exception:
                _LOGGER.exception("Unexpected error during search")  # key is masked
                errors["base"] = "unknown"
            else:
                if not results:
                    errors["base"] = "no_results"
                else:
                    self._results = {str(loc.id): loc for loc in results}
                    if len(results) == 1:
                        return await self._create(results[0])
                    return await self.async_step_location()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_API_KEY): API_KEY_SELECTOR,
                    vol.Required(CONF_QUERY, default=(user_input or {}).get(CONF_QUERY, "")): str,
                }
            ),
            errors=errors,
            description_placeholders={"api_url": API_INFO_URL},
        )

    async def async_step_location(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick one of the search results."""
        if user_input is not None:
            return await self._create(self._results[user_input[CONF_LOCATION_ID]])
        return self.async_show_form(
            step_id="location",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_LOCATION_ID): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(value=key, label=loc.label)
                                for key, loc in self._results.items()
                            ],
                            mode=SelectSelectorMode.LIST,
                        )
                    )
                }
            ),
        )

    async def _create(self, location: Location) -> ConfigFlowResult:
        await self.async_set_unique_id(str(location.id))
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=location.label,
            data={
                CONF_API_KEY: self._api_key,
                CONF_LOCATION_ID: location.id,
                CONF_LOCATION_NAME: location.name,
            },
        )

    # -- reauth ---------------------------------------------------------------
    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Start re-authentication after the API key was rejected."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new API key and check it before saving."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            key = user_input[CONF_API_KEY].strip()
            try:
                client = WillyWeatherClient(async_get_clientsession(self.hass), key)
                await client.async_search(entry.data[CONF_LOCATION_NAME])
            except WillyWeatherError as err:
                errors["base"] = _error_key(err)
            else:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_API_KEY: key})
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): API_KEY_SELECTOR}),
            description_placeholders={"location": entry.data[CONF_LOCATION_NAME]},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlowWithReload:
        """Return the options flow."""
        return WillyWeatherOptionsFlow()


def _minutes(minimum: int) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(
            min=minimum,
            max=MAX_INTERVAL,
            step=1,
            mode=NumberSelectorMode.BOX,
            unit_of_measurement="min",
        )
    )


class WillyWeatherOptionsFlow(OptionsFlowWithReload):
    """Polling, optional data and sensor selection."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Single form with every option."""
        if user_input is not None:
            if user_input[CONF_QUIET_START] == user_input[CONF_QUIET_END]:
                user_input[CONF_QUIET_HOURS] = False
            return self.async_create_entry(data=user_input)

        o = self.config_entry.options

        def opt(key: str, default: Any) -> Any:
            return o.get(key, default)

        hour = NumberSelector(
            NumberSelectorConfig(min=0, max=23, step=1, mode=NumberSelectorMode.BOX)
        )
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_OBSERVATION_INTERVAL,
                    default=opt(CONF_OBSERVATION_INTERVAL, DEFAULT_OBSERVATION_INTERVAL),
                ): _minutes(MIN_OBSERVATION_INTERVAL),
                vol.Required(
                    CONF_FORECAST_INTERVAL,
                    default=opt(CONF_FORECAST_INTERVAL, DEFAULT_FORECAST_INTERVAL),
                ): _minutes(MIN_FORECAST_INTERVAL),
                vol.Required(
                    CONF_QUIET_HOURS, default=opt(CONF_QUIET_HOURS, DEFAULT_QUIET_HOURS)
                ): BooleanSelector(),
                vol.Required(
                    CONF_QUIET_START, default=opt(CONF_QUIET_START, DEFAULT_QUIET_START)
                ): hour,
                vol.Required(CONF_QUIET_END, default=opt(CONF_QUIET_END, DEFAULT_QUIET_END)): hour,
                vol.Required(
                    CONF_INCLUDE_WARNINGS, default=opt(CONF_INCLUDE_WARNINGS, True)
                ): BooleanSelector(),
                vol.Required(
                    CONF_WARNINGS_INTERVAL,
                    default=opt(CONF_WARNINGS_INTERVAL, DEFAULT_WARNINGS_INTERVAL),
                ): _minutes(MIN_WARNINGS_INTERVAL),
                vol.Required(
                    CONF_WARNING_TYPES,
                    default=opt(CONF_WARNING_TYPES, DEFAULT_WARNING_TYPES),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            SelectOptionDict(value=k, label=label)
                            for k, (label, _icon) in WARNING_TYPES.items()
                        ],
                        multiple=True,
                        mode=SelectSelectorMode.LIST,
                    )
                ),
                vol.Required(
                    CONF_INCLUDE_WIND,
                    default=opt(CONF_INCLUDE_WIND, DEFAULT_OPTIONAL[CONF_INCLUDE_WIND]),
                ): BooleanSelector(),
                vol.Required(
                    CONF_INCLUDE_UV, default=opt(CONF_INCLUDE_UV, DEFAULT_OPTIONAL[CONF_INCLUDE_UV])
                ): BooleanSelector(),
                vol.Required(
                    CONF_INCLUDE_TIDES,
                    default=opt(CONF_INCLUDE_TIDES, DEFAULT_OPTIONAL[CONF_INCLUDE_TIDES]),
                ): BooleanSelector(),
                vol.Required(
                    CONF_INCLUDE_SWELL,
                    default=opt(CONF_INCLUDE_SWELL, DEFAULT_OPTIONAL[CONF_INCLUDE_SWELL]),
                ): BooleanSelector(),
                vol.Required(
                    CONF_INCLUDE_REGION_PRECIS, default=opt(CONF_INCLUDE_REGION_PRECIS, False)
                ): BooleanSelector(),
                vol.Required(
                    CONF_FORECAST_SENSOR_DAYS,
                    default=opt(CONF_FORECAST_SENSOR_DAYS, DEFAULT_FORECAST_SENSOR_DAYS),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=0, max=FORECAST_DAYS, step=1, mode=NumberSelectorMode.SLIDER
                    )
                ),
                vol.Required(
                    CONF_FORECAST_SENSORS,
                    default=opt(CONF_FORECAST_SENSORS, DEFAULT_FORECAST_SENSORS),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            SelectOptionDict(value=k, label=v)
                            for k, v in FORECAST_SENSOR_LABELS.items()
                        ],
                        multiple=True,
                        mode=SelectSelectorMode.LIST,
                    )
                ),
            }
        )
        return self.async_show_form(
            step_id="init",
            data_schema=schema,
            description_placeholders={"estimate": describe(self.config_entry.options)},
        )
