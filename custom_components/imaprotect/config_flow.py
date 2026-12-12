"""Config flow for the IMA Protect integration."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig

from .api import (
    ImaProtectApiClient,
    ImaProtectApiError,
    ImaProtectAuthError,
    parse_cookie_string,
)
from .const import (
    CONF_COOKIES,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

_COOKIE_SELECTOR = TextSelector(TextSelectorConfig(multiline=True))


async def _validate_cookies(hass: Any, raw_cookies: str) -> tuple[str, str | None]:
    """Validate cookies against IMA Protect and return (normalized_cookies, contract_pk)."""
    parsed = parse_cookie_string(raw_cookies)
    if not parsed:
        raise ImaProtectAuthError("Empty or invalid cookie format")

    session = async_create_clientsession(hass, cookie_jar=aiohttp.DummyCookieJar())
    try:
        api = ImaProtectApiClient(session, raw_cookies)
        await api.async_get_status()

        contract_pk: str | None = None
        try:
            contract = await api.async_get_contract_summary()
            pk = contract.get("contract", {}).get("pk")
            if pk is not None:
                contract_pk = str(pk)
        except ImaProtectApiError:
            _LOGGER.debug("Could not fetch contract metadata during validation")

        return api.cookies_header, contract_pk
    finally:
        await session.close()


class ImaProtectConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for IMA Protect."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                normalized_cookies, contract_pk = await _validate_cookies(
                    self.hass, user_input[CONF_COOKIES]
                )
            except ImaProtectAuthError:
                errors["base"] = "invalid_auth"
            except ImaProtectApiError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error validating IMA Protect cookies")
                errors["base"] = "unknown"
            else:
                unique_id = contract_pk or DOMAIN
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()

                return self.async_create_entry(
                    title="IMA Protect",
                    data={
                        CONF_COOKIES: normalized_cookies,
                        CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_COOKIES): _COOKIE_SELECTOR,
                vol.Optional(
                    CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL),
                ),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle re-authentication when session cookies expire."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Prompt user for fresh session cookies."""
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()

        if user_input is not None:
            try:
                normalized_cookies, _ = await _validate_cookies(
                    self.hass, user_input[CONF_COOKIES]
                )
            except ImaProtectAuthError:
                errors["base"] = "invalid_auth"
            except ImaProtectApiError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error during IMA Protect reauth")
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data_updates={CONF_COOKIES: normalized_cookies},
                )

        schema = vol.Schema({vol.Required(CONF_COOKIES): _COOKIE_SELECTOR})
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=schema,
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Create the options flow."""
        return ImaProtectOptionsFlow()


class ImaProtectOptionsFlow(OptionsFlow):
    """Handle options flow for IMA Protect."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        current_interval = self.config_entry.options.get(
            CONF_SCAN_INTERVAL,
            self.config_entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
        )
        schema = vol.Schema(
            {
                vol.Optional(CONF_SCAN_INTERVAL, default=current_interval): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL),
                )
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
