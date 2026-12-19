"""
Custom integration to integrate Run-Chicken with Home Assistant.

For more details about this integration, please refer to
https://github.com/bkanuka/ha-run-chicken
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from homeassistant.components.bluetooth import async_ble_device_from_address
from homeassistant.const import Platform
from homeassistant.exceptions import ConfigEntryNotReady

from .const import CONF_RECORD_RAW_BYTES
from .coordinator import RunChickenCoordinator
from .recorder import RawByteRecorder
from .run_chicken_ble.device import RunChickenDevice

_LOGGER = logging.getLogger(__name__)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.COVER,
    Platform.SENSOR,
]

type RunChickenConfigEntry = ConfigEntry[RunChickenCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: RunChickenConfigEntry) -> bool:
    """Set up a Run-Chicken door from a config entry."""
    address = entry.unique_id
    if address is None:
        msg = "No address found for Run-Chicken device."
        raise ConfigEntryNotReady(msg)

    ble_device = async_ble_device_from_address(hass, address, connectable=True)
    if ble_device is None:
        msg = f"BLE device with address {address} not found."
        raise ConfigEntryNotReady(msg)

    _LOGGER.debug("Setting up Run-Chicken device %s", address)
    device = RunChickenDevice(ble_device)
    if entry.options.get(CONF_RECORD_RAW_BYTES):
        # Sanitise the address for a filesystem- and editor-friendly name.
        recording_path = hass.config.path(f"run_chicken_{address.replace(':', '').lower()}.log")
        device.raw_recorder = RawByteRecorder(hass, recording_path).record
        _LOGGER.info("Run-Chicken raw-byte recording enabled, writing to %s", recording_path)

    door_coordinator = RunChickenCoordinator(hass, entry, device)
    try:
        await door_coordinator.async_init()
        entry.runtime_data = door_coordinator
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        await device.async_disconnect()
        raise
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RunChickenConfigEntry) -> bool:
    """Unload a config entry."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.device.async_disconnect()
    return True
