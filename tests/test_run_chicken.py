"""Regression tests for Run-Chicken, with BLE and wall-clock time simulated."""

# These tests use stdlib unittest, not pytest.
# ruff: noqa: PT009, PT027

from __future__ import annotations

import asyncio
import struct
from datetime import UTC, datetime, timedelta
from types import MappingProxyType, SimpleNamespace
from typing import TYPE_CHECKING
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from bleak import BLEDevice
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.run_chicken import async_setup_entry
from custom_components.run_chicken.coordinator import RunChickenCoordinator
from custom_components.run_chicken.cover import RunChickenCoverEntity
from custom_components.run_chicken.run_chicken_ble.device import RunChickenDevice
from custom_components.run_chicken.sensor import async_setup_entry as async_setup_sensors

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

ADDRESS = "AA:BB:CC:DD:EE:FF"
MORNING = datetime(2026, 12, 19, 6, tzinfo=UTC)
EVENING = MORNING.replace(hour=20)


def frame(now: datetime, *, closed: bool = False, under_load: bool = False) -> bytearray:
    """Build a T-50 status frame with a 06:00 / 20:00 UTC schedule."""
    data = bytearray(42)
    data[0] = 0xB5 if under_load else 0xB0
    struct.pack_into("<I", data, 1, int(now.timestamp()))
    data[13] = 61 if under_load else 80
    data[17] = int(closed)
    data[19:25] = bytes((1, 1, 6, 0, 20, 0))
    return data


def make_entry(*, persistent: bool = False) -> ConfigEntry:
    """Create the entry in the state HA uses when calling integration setup."""
    return ConfigEntry(
        domain="run_chicken",
        title="T-50",
        data={},
        options={"persistent_connection": persistent},
        unique_id=ADDRESS,
        version=1,
        minor_version=1,
        source="user",
        state=ConfigEntryState.SETUP_IN_PROGRESS,
        discovery_keys=MappingProxyType({}),
        subentries_data=None,
    )


class TestRunChicken(IsolatedAsyncioTestCase):
    """Exercise entry setup, cover and sensors against a simulated door."""

    async def asyncSetUp(self) -> None:
        """Set up real HA coordinator machinery and fake Bluetooth I/O."""
        self.hass = HomeAssistant(".")
        self.entry = make_entry()
        self.ble_device = BLEDevice(ADDRESS, "T-50", {})
        self.device = RunChickenDevice(self.ble_device)
        self.addAsyncCleanup(self.device.async_disconnect)
        self.now = MORNING - timedelta(minutes=15)
        self.timers: dict[datetime, Callable[[datetime], Awaitable[None]]] = {}
        self.polls = AsyncMock(side_effect=lambda _: frame(self.now, closed=True))
        self.connections: list[Mock] = []
        self.connect = AsyncMock(side_effect=self.connect_door)
        self.enterContext(
            patch("custom_components.run_chicken.run_chicken_ble.device.establish_connection", self.connect)
        )
        self.enterContext(
            patch("custom_components.run_chicken.coordinator.async_register_callback", return_value=Mock())
        )
        self.enterContext(
            patch("custom_components.run_chicken.coordinator.async_track_point_in_utc_time", side_effect=self.track)
        )
        self.enterContext(
            patch("custom_components.run_chicken.coordinator.dt_util.utcnow", side_effect=lambda: self.now)
        )

    def connect_door(self, *_args: object, **_kwargs: object) -> Mock:
        """Create a new fake link each time BLE connects."""
        client = Mock(address=ADDRESS, is_connected=True, read_gatt_char=self.polls)
        client.start_notify = AsyncMock()
        client.write_gatt_char = AsyncMock()
        client.disconnect = AsyncMock(side_effect=lambda: setattr(client, "is_connected", False))
        self.connections.append(client)
        return client

    def track(
        self, _hass: HomeAssistant, callback: Callable[[datetime], Awaitable[None]], when: datetime
    ) -> Callable[[], None]:
        """Record the next HA time event until it fires or is cancelled."""
        self.timers[when] = callback
        return lambda: self.timers.pop(when, None)

    async def fire_poll(self, when: datetime) -> None:
        """Advance the clock and fire the registered HA time event."""
        self.now = when
        await self.timers.pop(when)(when)

    async def test_failed_poll_is_unknown_and_manual_services_still_work(self) -> None:
        """A dropped link must not leave the cover unavailable or stale."""
        coordinator = RunChickenCoordinator(self.hass, self.entry, self.device)
        await coordinator.async_init()
        cover = RunChickenCoverEntity(coordinator)
        self.assertEqual(cover.unique_id, f"run_chicken_{ADDRESS}")
        self.assertEqual(cover.state, "closed")

        self.polls.side_effect = UpdateFailed("read failed")
        await cover.async_update()
        self.assertTrue(cover.available)
        self.assertIsNone(cover.state)
        self.assertFalse(self.connections[0].is_connected)

        await cover.async_open_cover()
        await cover.async_close_cover()
        self.assertEqual(len(self.connections), 2)
        self.assertEqual(
            [(call.args[1][0], call.args[1][21]) for call in self.connections[1].write_gatt_char.await_args_list],
            [(1, 0), (0, 1), (0, 2)],
        )
        self.assertIsNone(cover.state)
        self.polls.side_effect = lambda _: frame(self.now)
        # Refresh again immediately, bypassing the manual service's debounce.
        await coordinator.async_refresh()
        self.assertEqual(cover.state, "open")

    async def test_failed_write_releases_existing_link(self) -> None:
        """A failed command cancels its old release timer without keeping the link."""
        await self.device.poll_device()
        client = self.connections[0]
        client.write_gatt_char.side_effect = UpdateFailed("write failed")
        with self.assertRaisesRegex(UpdateFailed, "write failed"):
            await self.device.async_open()
        self.assertFalse(client.is_connected)
        await self.device.async_close()
        self.assertEqual(len(self.connections), 2)

    async def test_on_demand_poll_releases_and_next_command_reconnects(self) -> None:
        """A successful poll drops the link after its configured grace period."""
        self.device.persistent = False
        released = asyncio.Event()
        with patch("custom_components.run_chicken.run_chicken_ble.device.RELEASE_AFTER_POLL_SECONDS", 0):
            await self.device.poll_device()
        self.connections[0].disconnect.side_effect = released.set
        await asyncio.wait_for(released.wait(), timeout=1)
        await self.device.async_open()
        self.assertEqual(len(self.connections), 2)

    async def test_failed_notification_setup_releases_new_link(self) -> None:
        """A connection without a subscription must not be leaked or reused."""
        client = self.connect_door()
        client.start_notify.side_effect = UpdateFailed("subscribe failed")
        self.connect.side_effect = [client, self.connect_door()]
        self.device.notification_callback = Mock()
        with self.assertRaisesRegex(UpdateFailed, "subscribe failed"):
            await self.device.poll_device()
        self.assertFalse(client.is_connected)
        await self.device.async_open()
        self.connections[1].start_notify.assert_awaited_once()

    async def test_failed_platform_setup_releases_persistent_link(self) -> None:
        """Config-entry setup must disconnect even after a successful first poll."""
        self.hass.config_entries = SimpleNamespace(
            async_forward_entry_setups=AsyncMock(side_effect=RuntimeError("platform setup failed"))
        )
        with (
            patch("custom_components.run_chicken.async_ble_device_from_address", return_value=self.ble_device),
            self.assertRaisesRegex(RuntimeError, "platform setup failed"),
        ):
            await async_setup_entry(self.hass, make_entry(persistent=True))
        self.assertFalse(self.connections[0].is_connected)

    async def test_early_manual_open_does_not_skip_scheduled_checks(self) -> None:
        """An open door before 06:00 and a rollover after it don't cancel the poll."""
        coordinator = RunChickenCoordinator(self.hass, self.entry, self.device)
        await coordinator.async_init()
        cover = RunChickenCoverEntity(coordinator)
        morning_poll = MORNING + timedelta(minutes=3)
        self.assertEqual(list(self.timers), [morning_poll])

        await cover.async_open_cover()
        self.polls.side_effect = lambda _: frame(self.now)
        await cover.async_update()
        self.assertEqual(cover.state, "open")
        self.assertEqual(list(self.timers), [morning_poll])

        self.now = MORNING + timedelta(minutes=1)
        self.polls.side_effect = UpdateFailed("temporary interference")
        await coordinator.async_refresh()
        self.assertEqual(list(self.timers), [morning_poll])
        self.polls.side_effect = lambda _: frame(self.now)
        await coordinator.async_refresh()
        self.assertEqual(list(self.timers), [morning_poll])
        await self.fire_poll(morning_poll)
        self.assertEqual(list(self.timers), [EVENING + timedelta(minutes=3)])
        self.assertEqual(self.polls.await_count, 5)

    async def test_failed_scheduled_poll_retries_until_recovered(self) -> None:
        """Consecutive failures each schedule a retry, then the next door event wins."""
        coordinator = RunChickenCoordinator(self.hass, self.entry, self.device)
        await coordinator.async_init()
        self.polls.side_effect = UpdateFailed("out of range")
        await self.fire_poll(MORNING + timedelta(minutes=3))
        self.assertEqual(list(self.timers), [MORNING + timedelta(minutes=18)])
        await self.fire_poll(MORNING + timedelta(minutes=18))
        self.assertEqual(list(self.timers), [MORNING + timedelta(minutes=33)])
        self.polls.side_effect = lambda _: frame(self.now)
        await self.fire_poll(MORNING + timedelta(minutes=33))
        self.assertEqual(list(self.timers), [EVENING + timedelta(minutes=3)])

    async def test_battery_sensors_keep_idle_and_motor_readings_separate(self) -> None:
        """Expose the calibrated idle and under-load voltages on the same door."""
        self.device.data_from_bytes(frame(self.now, under_load=True))
        coordinator = RunChickenCoordinator(self.hass, self.entry, self.device)
        await coordinator.async_init()
        self.entry.runtime_data = coordinator
        add_entities = Mock()
        await async_setup_sensors(self.hass, self.entry, add_entities)
        sensors = {sensor.unique_id.rsplit(f"{ADDRESS}_", 1)[1]: sensor for sensor in add_entities.call_args.args[0]}
        self.assertEqual(sensors["battery_voltage"].native_value, 2.99)
        self.assertEqual(sensors["battery_voltage_under_load"].native_value, 2.77)
        self.assertEqual(sensors["battery"].native_value, 84)
