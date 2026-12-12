"""Alarm control panel platform for IMA Protect."""

from __future__ import annotations

from homeassistant.components.alarm_control_panel import (
    AlarmControlPanelEntity,
    AlarmControlPanelEntityFeature,
    AlarmControlPanelState,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import ImaProtectApiError, ImaProtectAuthError
from .const import DOMAIN, STATUS_OFF, STATUS_ON, STATUS_PARTIAL
from .coordinator import ImaProtectCoordinator

STATUS_TO_HA_STATE: dict[str, AlarmControlPanelState] = {
    STATUS_OFF: AlarmControlPanelState.DISARMED,
    STATUS_PARTIAL: AlarmControlPanelState.ARMED_HOME,
    STATUS_ON: AlarmControlPanelState.ARMED_AWAY,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the IMA Protect alarm control panel."""
    coordinator: ImaProtectCoordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    async_add_entities([ImaProtectAlarmControlPanel(coordinator, entry)])


class ImaProtectAlarmControlPanel(
    CoordinatorEntity[ImaProtectCoordinator], AlarmControlPanelEntity
):
    """Representation of an IMA Protect alarm panel."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_code_arm_required = False
    _attr_supported_features = (
        AlarmControlPanelEntityFeature.ARM_HOME
        | AlarmControlPanelEntityFeature.ARM_AWAY
    )

    def __init__(
        self,
        coordinator: ImaProtectCoordinator,
        entry: ConfigEntry,
    ) -> None:
        """Initialize the alarm entity."""
        super().__init__(coordinator)
        unique_base = entry.unique_id or entry.entry_id
        self._attr_unique_id = f"{unique_base}_alarm"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, unique_base)},
            name="IMA Protect",
            manufacturer="IMA Protect",
            model="Alarme télésurveillée",
        )

    @property
    def alarm_state(self) -> AlarmControlPanelState | None:
        """Return the current state of the alarm."""
        if self.coordinator.data is None:
            return None
        return STATUS_TO_HA_STATE.get(self.coordinator.data)

    async def _async_send_command(self, target_status: str) -> None:
        """Send an arm/disarm command and refresh coordinator state."""
        try:
            await self.coordinator.api.async_set_status(target_status)
        except ImaProtectAuthError as err:
            self.coordinator.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError(
                "Session IMA Protect expirée : reconnectez l'intégration."
            ) from err
        except ImaProtectApiError as err:
            raise HomeAssistantError(
                f"Impossible de piloter l'alarme IMA Protect : {err}"
            ) from err

        self.coordinator.persist_cookies_if_changed()
        await self.coordinator.async_request_refresh()

    async def async_alarm_disarm(self, code: str | None = None) -> None:
        """Disarm the alarm."""
        await self._async_send_command(STATUS_OFF)

    async def async_alarm_arm_home(self, code: str | None = None) -> None:
        """Arm the alarm in partial (home) mode."""
        await self._async_send_command(STATUS_PARTIAL)

    async def async_alarm_arm_away(self, code: str | None = None) -> None:
        """Arm the alarm in total (away) mode."""
        await self._async_send_command(STATUS_ON)
