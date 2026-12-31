"""Tests for the zone timing gate in PWMController."""

import pytest
import math
from unittest.mock import ANY, MagicMock, AsyncMock, patch
from custom_components.adaptive_climate.managers.pwm_controller import PWMController

PWM_MODULE = "custom_components.adaptive_climate.managers.pwm_controller"


@pytest.fixture
def mock_thermostat():
    thermostat = MagicMock()
    thermostat.entity_id = "climate.test"
    return thermostat


def _heater(active: bool = False) -> MagicMock:
    heater = MagicMock()
    heater.is_active = MagicMock(return_value=active)
    heater.get_entities = MagicMock(return_value=["switch.heater"])
    heater.async_turn_on = AsyncMock()
    heater.async_turn_off = AsyncMock()
    return heater


def _timed_controller(thermostat) -> PWMController:
    return PWMController(
        thermostat=thermostat,
        pwm_duration=2700,
        difference=100,
        min_open_time=900,
        min_closed_time=0,
        valve_actuation_time=0,
    )


async def _switch(
    controller,
    heater,
    output=50.0,
    time_changed=None,
    force_on=False,
    force_off=False,
    set_time_changed=None,
    cycle_start=0.0,
    hvac_mode=None,
):
    import time
    from homeassistant.components.climate import HVACMode

    await controller.async_pwm_switch(
        control_output=output,
        hvac_mode=hvac_mode or HVACMode.HEAT,
        heater_controller=heater,
        get_cycle_start_time=MagicMock(return_value=cycle_start),
        set_is_heating=MagicMock(),
        set_last_heat_cycle_time=MagicMock(),
        time_changed=time.monotonic() if time_changed is None else time_changed,
        set_time_changed=set_time_changed or MagicMock(),
        force_on=force_on,
        force_off=force_off,
        set_force_on=MagicMock(),
        set_force_off=MagicMock(),
    )


@pytest.mark.asyncio
class TestPWMControllerWithoutZoneTiming:
    @pytest.mark.parametrize(
        ("output", "accumulator", "active", "passed", "flags", "calls", "time_changed_set"),
        [
            pytest.param(0.0, 0.0, False, 0.0, {}, ["get_entities", "async_turn_off"], False, id="no_demand"),
            pytest.param(
                10.0, 0.0, False, 0.0, {}, ["get_entities", "is_active", "async_turn_off"], False, id="accumulate"
            ),
            pytest.param(
                10.0, 900.0, False, 0.0, {}, ["get_entities", "is_active", "async_turn_on"], True, id="accumulator_fire"
            ),
            pytest.param(
                10.0,
                900.0,
                False,
                0.0,
                {"at_target": True},
                ["get_entities", "is_active", "async_turn_off"],
                False,
                id="accumulator_at_target",
            ),
            pytest.param(
                50.0, 0.0, False, 1350.0, {}, ["get_entities", "is_active", "async_turn_on"], True, id="normal_on"
            ),
            pytest.param(
                50.0, 0.0, False, 0.0, {}, ["get_entities", "is_active", "async_turn_off"], False, id="normal_wait"
            ),
            pytest.param(
                50.0,
                0.0,
                False,
                0.0,
                {"force_on": True},
                ["get_entities", "is_active", "async_turn_on"],
                True,
                id="force_on",
            ),
            pytest.param(
                50.0, 0.0, True, 0.0, {}, ["get_entities", "is_active", "async_turn_on"], False, id="active_stays_on"
            ),
            pytest.param(
                50.0,
                0.0,
                True,
                1350.0,
                {},
                ["get_entities", "is_active", "async_turn_off"],
                True,
                id="active_turns_off",
            ),
            pytest.param(
                50.0,
                0.0,
                True,
                0.0,
                {"force_off": True},
                ["get_entities", "is_active", "async_turn_off"],
                True,
                id="force_off",
            ),
        ],
    )
    async def test_switching_branches_make_the_same_heater_calls(
        self, mock_thermostat, output, accumulator, active, passed, flags, calls, time_changed_set
    ):
        import time

        if flags.get("at_target"):
            mock_thermostat._current_temp = 21.0
            mock_thermostat._target_temp = 20.0
        controller = _timed_controller(mock_thermostat)
        controller.set_duty_accumulator(accumulator)
        heater = _heater(active)
        set_time_changed = MagicMock()

        await _switch(
            controller,
            heater,
            output,
            time.monotonic() - passed,
            force_on=flags.get("force_on", False),
            force_off=flags.get("force_off", False),
            set_time_changed=set_time_changed,
        )

        assert [name for name, _, _ in heater.method_calls] == calls
        assert set_time_changed.called is time_changed_set
        if flags.get("at_target"):
            assert controller.duty_accumulator_seconds == 0.0


def _zone_set(may_start: bool = False) -> MagicMock:
    zone_set = MagicMock()
    zone_set.may_start = MagicMock(return_value=may_start)
    return zone_set


@pytest.mark.asyncio
class TestPWMControllerZoneTiming:
    async def test_without_a_set_the_own_timer_decides(self, mock_thermostat):
        import time

        heater = _heater()
        await _switch(_timed_controller(mock_thermostat), heater, time_changed=time.monotonic() - 1350)

        heater.async_turn_on.assert_awaited()

    async def test_skip_slot_once_without_a_set_changes_nothing(self, mock_thermostat):
        controller = _timed_controller(mock_thermostat)
        controller.skip_slot_once()
        heater = _heater()

        await _switch(controller, heater)

        heater.async_turn_off.assert_awaited()
        heater.async_turn_on.assert_not_awaited()

    async def test_slot_not_reached_keeps_the_zone_off(self, mock_thermostat):
        import time

        controller = _timed_controller(mock_thermostat)
        zone_set = _zone_set(may_start=False)
        controller.set_zone_timing(zone_set)
        heater = _heater()

        await _switch(controller, heater, time_changed=time.monotonic() - 1350)

        heater.async_turn_off.assert_awaited()
        zone_set.mark_started.assert_not_called()

    async def test_slot_reached_starts_before_the_own_timer(self, mock_thermostat):
        controller = _timed_controller(mock_thermostat)
        zone_set = _zone_set(may_start=True)
        controller.set_zone_timing(zone_set)
        heater = _heater()

        await _switch(controller, heater)

        heater.async_turn_on.assert_awaited()
        zone_set.mark_started.assert_called_once()

    async def test_gate_gets_the_own_timer_due_time(self, mock_thermostat):
        import time

        controller = _timed_controller(mock_thermostat)
        zone_set = _zone_set()
        controller.set_zone_timing(zone_set)
        time_changed = time.monotonic() - 100

        await _switch(controller, _heater(), time_changed=time_changed)

        assert zone_set.may_start.call_args.kwargs["due_at"] == time_changed + 1350

    async def test_force_on_skips_the_gate(self, mock_thermostat):
        controller = _timed_controller(mock_thermostat)
        zone_set = _zone_set(may_start=False)
        controller.set_zone_timing(zone_set)
        heater = _heater()

        await _switch(controller, heater, force_on=True)

        heater.async_turn_on.assert_awaited()
        zone_set.mark_started.assert_called()

    async def test_lowered_setpoint_in_cool_skips_the_gate(self, mock_thermostat):
        from homeassistant.components.climate import HVACMode

        controller = _timed_controller(mock_thermostat)
        zone_set = _zone_set(may_start=False)
        controller.set_zone_timing(zone_set)
        heater = _heater()

        await _switch(controller, heater, output=-50.0, force_off=True, hvac_mode=HVACMode.COOL)

        heater.async_turn_on.assert_awaited()
        zone_set.mark_started.assert_called_once()

    async def test_without_a_set_force_off_in_cool_leaves_the_own_timer(self, mock_thermostat):
        from homeassistant.components.climate import HVACMode

        heater = _heater()

        await _switch(_timed_controller(mock_thermostat), heater, output=-50.0, force_off=True, hvac_mode=HVACMode.COOL)

        heater.async_turn_on.assert_not_awaited()
        heater.async_turn_off.assert_awaited()

    async def test_start_is_booked_at_the_time_before_the_turn_on(self, mock_thermostat):
        controller = _timed_controller(mock_thermostat)
        zone_set = _zone_set(may_start=True)
        controller.set_zone_timing(zone_set)
        heater = _heater()

        with patch(f"{PWM_MODULE}.time") as clock:
            clock.monotonic.return_value = 1000.0
            heater.async_turn_on.side_effect = lambda **_: setattr(clock.monotonic, "return_value", 1010.0)
            await _switch(controller, heater, time_changed=0.0)

        zone_set.mark_started.assert_called_once_with("climate.test", 1000.0, 900.0)

    async def test_skip_slot_once_is_used_up_by_one_start(self, mock_thermostat):
        controller = _timed_controller(mock_thermostat)
        controller.set_zone_timing(_zone_set(may_start=False))
        controller.skip_slot_once()
        heater = _heater()

        await _switch(controller, heater)
        heater.async_turn_on.assert_awaited_once()

        heater.reset_mock()
        await _switch(controller, heater)
        heater.async_turn_on.assert_not_awaited()
        heater.async_turn_off.assert_awaited()

    async def test_reports_commanded_on_time_and_zero_without_demand(self, mock_thermostat):
        controller = _timed_controller(mock_thermostat)
        zone_set = _zone_set()
        controller.set_zone_timing(zone_set)

        await _switch(controller, _heater(), output=50.0)
        zone_set.report.assert_called_with("climate.test", "heat", 1350, ANY, None)

        await _switch(controller, _heater(), output=0.0)
        zone_set.report.assert_called_with("climate.test", "heat", 0, ANY, None)

    async def test_open_valve_reports_when_it_closes(self, mock_thermostat):
        controller = _timed_controller(mock_thermostat)
        zone_set = _zone_set()
        controller.set_zone_timing(zone_set)

        await _switch(controller, _heater(active=True), output=50.0, time_changed=1000.0)

        zone_set.report.assert_called_with("climate.test", "heat", 1350, ANY, 2350.0)

    async def test_valve_held_open_by_its_minimum_open_time_reports_when_that_ends(self, mock_thermostat):
        import time

        controller = _timed_controller(mock_thermostat)
        zone_set = _zone_set()
        controller.set_zone_timing(zone_set)
        opened = time.monotonic() - 60

        await _switch(controller, _heater(active=True), output=0.0, time_changed=opened)

        zone_set.report.assert_called_with("climate.test", "heat", 0.0, ANY, opened + 900)

    async def test_accumulator_pulse_waits_for_its_slot(self, mock_thermostat):
        controller = _timed_controller(mock_thermostat)
        zone_set = _zone_set(may_start=False)
        controller.set_zone_timing(zone_set)
        controller.set_duty_accumulator(900)
        heater = _heater()

        await _switch(controller, heater, output=10.0)
        heater.async_turn_off.assert_awaited()
        assert controller.duty_accumulator_seconds >= 900

        zone_set.may_start.return_value = True
        before = controller.duty_accumulator_seconds
        heater.reset_mock()
        await _switch(controller, heater, output=10.0)
        heater.async_turn_on.assert_awaited()
        assert controller.duty_accumulator_seconds == before - 900
        zone_set.mark_started.assert_called()

    async def test_full_output_reports_a_full_period(self, mock_thermostat):
        from homeassistant.components.climate import HVACMode
        from custom_components.adaptive_climate.managers.heater_controller import HeaterController

        heater = HeaterController(
            hass=MagicMock(),
            thermostat=mock_thermostat,
            heater_entity_id=["switch.heater"],
            cooler_entity_id=None,
            demand_switch_entity_id=None,
            heater_polarity_invert=False,
            pwm=2700,
            difference=100.0,
            min_open_time=900.0,
            min_closed_time=0.0,
        )
        heater.get_entities = MagicMock(return_value=["switch.heater"])
        heater.is_active = MagicMock(return_value=False)
        heater.async_turn_on = AsyncMock()
        zone_set = _zone_set()
        heater.pwm_controller.set_zone_timing(zone_set)

        await heater.async_set_control_value(
            control_output=100.0,
            hvac_mode=HVACMode.HEAT,
            get_cycle_start_time=MagicMock(return_value=0.0),
            set_is_heating=MagicMock(),
            set_last_heat_cycle_time=MagicMock(),
            time_changed=0.0,
            set_time_changed=MagicMock(),
            force_on=False,
            force_off=False,
            set_force_on=MagicMock(),
            set_force_off=MagicMock(),
        )

        zone_set.report.assert_called_once_with("climate.test", "heat", 2700, ANY, math.inf)
        zone_set.mark_started.assert_called_once()

    async def test_slot_inside_min_closed_time_is_not_claimed(self, mock_thermostat):
        import time

        controller = PWMController(
            thermostat=mock_thermostat,
            pwm_duration=2700,
            difference=100,
            min_open_time=900,
            min_closed_time=900,
            valve_actuation_time=0,
        )
        zone_set = _zone_set(may_start=True)
        controller.set_zone_timing(zone_set)
        heater = _heater()

        await _switch(controller, heater, cycle_start=time.monotonic())
        heater.async_turn_on.assert_not_awaited()
        zone_set.mark_started.assert_not_called()
        zone_set.may_start.assert_not_called()

        await _switch(controller, heater, cycle_start=time.monotonic() - 900)
        heater.async_turn_on.assert_awaited()
        zone_set.mark_started.assert_called_once()

    async def test_accumulator_pulse_cancelled_at_target_claims_no_slot(self, mock_thermostat):
        mock_thermostat._current_temp = 21.0
        mock_thermostat._target_temp = 20.0
        controller = _timed_controller(mock_thermostat)
        zone_set = _zone_set(may_start=True)
        controller.set_zone_timing(zone_set)
        controller.set_duty_accumulator(900)
        heater = _heater()

        await _switch(controller, heater, output=10.0)

        heater.async_turn_on.assert_not_awaited()
        zone_set.may_start.assert_not_called()

    async def test_skip_slot_once_lapses_without_demand(self, mock_thermostat):
        controller = _timed_controller(mock_thermostat)
        controller.set_zone_timing(_zone_set(may_start=False))
        controller.skip_slot_once()
        heater = _heater()

        await _switch(controller, heater, output=0.0)
        await _switch(controller, heater, output=50.0)

        heater.async_turn_on.assert_not_awaited()

    async def test_no_commanded_on_time_reports_zero_and_keeps_the_own_timer(self, mock_thermostat):
        import time

        pipeline = MagicMock()
        pipeline.committed_heat_remaining.return_value = 10_000.0
        controller = PWMController(
            thermostat=mock_thermostat,
            pwm_duration=2700,
            difference=100,
            min_open_time=900,
            min_closed_time=0,
            valve_actuation_time=0,
            heat_pipeline=pipeline,
        )
        zone_set = _zone_set(may_start=True)
        controller.set_zone_timing(zone_set)
        heater = _heater()

        await _switch(controller, heater)
        heater.async_turn_on.assert_not_awaited()
        zone_set.report.assert_called_with("climate.test", "heat", 0, ANY, None)

        await _switch(controller, heater, time_changed=time.monotonic() - 2700)
        heater.async_turn_on.assert_awaited()
        zone_set.may_start.assert_not_called()
        zone_set.mark_started.assert_not_called()

    async def test_accumulator_due_at_is_when_the_threshold_was_first_reached(self, mock_thermostat):
        controller = _timed_controller(mock_thermostat)
        zone_set = _zone_set(may_start=False)
        controller.set_zone_timing(zone_set)
        controller.set_duty_accumulator(900)

        with patch(f"{PWM_MODULE}.time") as clock:
            clock.monotonic.return_value = 1000.0
            await _switch(controller, _heater(), output=10.0)
            clock.monotonic.return_value = 1060.0
            await _switch(controller, _heater(), output=10.0)

        assert [c.kwargs["due_at"] for c in zone_set.may_start.call_args_list] == [1000.0, 1000.0]

    async def test_stale_threshold_time_is_cleared_below_the_threshold(self, mock_thermostat):
        controller = _timed_controller(mock_thermostat)
        zone_set = _zone_set(may_start=False)
        controller.set_zone_timing(zone_set)
        controller.set_duty_accumulator(900)

        with patch(f"{PWM_MODULE}.time") as clock:
            clock.monotonic.return_value = 1000.0
            await _switch(controller, _heater(), output=10.0)
            clock.monotonic.return_value = 2000.0
            await _switch(controller, _heater(), output=50.0)  # normal output zeroes the accumulator directly
            await _switch(controller, _heater(), output=10.0)
            controller.set_duty_accumulator(900)
            clock.monotonic.return_value = 3000.0
            await _switch(controller, _heater(), output=10.0)

        assert zone_set.may_start.call_args.kwargs["due_at"] == 3000.0


def test_reports_the_mode_of_the_device_it_drives(mock_thermostat):
    from homeassistant.components.climate import HVACMode

    controller = _timed_controller(mock_thermostat)
    zone_set = _zone_set()
    controller.set_zone_timing(zone_set)

    controller.report_output(HVACMode.HEAT_COOL, 600)
    controller.report_output(HVACMode.COOL, 600)

    assert [c.args[1] for c in zone_set.report.call_args_list] == ["heat", "cool"]


@pytest.mark.asyncio
async def test_second_zone_on_a_real_sequential_set_waits_for_the_first_pulse_less_the_handover():
    from custom_components.adaptive_climate.const import ZoneTiming
    from custom_components.adaptive_climate.managers.zone_timing import ZoneTimingSet

    zone_set = ZoneTimingSet("house", ZoneTiming.SEQUENTIAL, 2700, {})
    controllers, heaters = {}, {}
    for zone_id in ("climate.a", "climate.b"):
        thermostat = MagicMock()
        thermostat.entity_id = zone_id
        controllers[zone_id] = _timed_controller(thermostat)
        controllers[zone_id].set_zone_timing(zone_set)
        zone_set.add_member(zone_id, 120, 0)
        heaters[zone_id] = _heater()

    with patch(f"{PWM_MODULE}.time") as clock:

        async def tick(zone_id, now):
            clock.monotonic.return_value = now
            heaters[zone_id].reset_mock()
            await _switch(controllers[zone_id], heaters[zone_id], time_changed=1000.0 - 1350)
            return heaters[zone_id].async_turn_on.await_count == 1

        assert await tick("climate.a", 1000.0)
        assert not await tick("climate.b", 1000.0)
        assert not await tick("climate.b", 1000.0 + 1350 - 120 - 1)
        assert await tick("climate.b", 1000.0 + 1350 - 120)


def _controller(thermostat, close_offset=0.0) -> PWMController:
    return PWMController(
        thermostat=thermostat,
        pwm_duration=900,
        difference=100,
        min_open_time=0,
        min_closed_time=0,
        valve_actuation_time=close_offset * 2,
    )


@pytest.mark.asyncio
class TestPWMControllerBlockTimes:
    async def test_open_valve_reports_when_it_closes_and_the_next_period(self, mock_thermostat):
        import time

        controller = _controller(mock_thermostat, close_offset=10)
        changed = time.monotonic() - 100
        await _switch(controller, _heater(active=True), output=100 / 3, time_changed=changed)
        # on-time 300 + actuation 20, closing command 10 s early
        assert controller.closes_at == pytest.approx(changed + 310)
        assert controller.next_open_at == pytest.approx(changed + 900)

    async def test_closed_valve_reports_its_own_timer(self, mock_thermostat):
        import time

        controller = _controller(mock_thermostat)
        await _switch(controller, _heater(), output=100 * 300 / 900, time_changed=time.monotonic() - 200)
        assert controller.closes_at is None
        assert controller.next_open_at == pytest.approx(time.monotonic() + 400, abs=1)

    async def test_closed_valve_past_due_is_not_clamped(self, mock_thermostat):
        import time

        controller = _controller(mock_thermostat)
        controller.set_zone_timing(_zone_set(may_start=False))
        controller._zone_set.planned_start.return_value = None
        await _switch(controller, _heater(), output=100 * 300 / 900, time_changed=time.monotonic() - 1000)
        assert controller.next_open_at < time.monotonic()

    async def test_planned_slot_is_used_until_the_pulse_has_started(self, mock_thermostat):
        import time

        controller = _controller(mock_thermostat)
        zone_set = _zone_set(may_start=False)
        zone_set.planned_start.return_value = 12345.0
        controller.set_zone_timing(zone_set)
        await _switch(controller, _heater(), output=100 / 3, time_changed=time.monotonic() - 100)
        assert controller.next_open_at == 12345.0
        zone_set.planned_start.return_value = None
        await _switch(controller, _heater(), output=100 / 3, time_changed=time.monotonic() - 100)
        assert controller.next_open_at == pytest.approx(time.monotonic() + 500, abs=1)

    async def test_no_demand_clears_both(self, mock_thermostat):
        import time

        controller = _controller(mock_thermostat)
        await _switch(controller, _heater(active=True), output=50.0, time_changed=time.monotonic())
        assert controller.closes_at is not None
        await _switch(controller, _heater(active=True), output=0.0)
        assert controller.closes_at is None and controller.next_open_at is None

    async def test_accumulating_output_projects_when_the_threshold_is_reached(self, mock_thermostat):
        import time

        controller = PWMController(mock_thermostat, 900, 100, 300, 0, 0)
        controller.set_duty_accumulator(150)  # half way
        await _switch(controller, _heater(), output=10.0)
        assert controller.closes_at is None
        # 150 s to go at 10 % duty
        assert controller.next_open_at == pytest.approx(time.monotonic() + 1500, abs=1)
