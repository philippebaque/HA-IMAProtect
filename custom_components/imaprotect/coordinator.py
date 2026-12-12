"""DataUpdateCoordinator for the IMA Protect integration."""

from __future__ import annotations

from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import ImaProtectApiClient, ImaProtectApiError, ImaProtectAuthError
from .const import CONF_COOKIES, CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)


class ImaProtectCoordinator(DataUpdateCoordinator[str]):
    """Coordinator polling IMA Protect alarm status and persisting refreshed cookies."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        api: ImaProtectApiClient,
    ) -> None:
        """Initialize the coordinator."""
        scan_seconds = config_entry.options.get(
            CONF_SCAN_INTERVAL,
            config_entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
        )
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_seconds),
        )
        self.config_entry = config_entry
        self.api = api

    def persist_cookies_if_changed(self) -> None:
        """Persist updated session/WAF cookies back into the ConfigEntry."""
        current_header = self.api.cookies_header
        if current_header and current_header != self.config_entry.data.get(CONF_COOKIES):
            new_data = {**self.config_entry.data, CONF_COOKIES: current_header}
            self.hass.config_entries.async_update_entry(self.config_entry, data=new_data)
            _LOGGER.debug("Persisted refreshed IMA Protect cookies")

    async def _async_update_data(self) -> str:
        """Fetch latest alarm status from IMA Protect."""
        try:
            status = await self.api.async_get_status()
        except ImaProtectAuthError as err:
            raise ConfigEntryAuthFailed(
                "La session IMA Protect a expiré. Mettez à jour le cookie."
            ) from err
        except ImaProtectApiError as err:
            raise UpdateFailed(f"Erreur de communication avec IMA Protect : {err}") from err

        self.persist_cookies_if_changed()
        return status
