"""Tests for PWMController with valve actuation time support."""

import pytest
from unittest.mock import ANY, MagicMock, AsyncMock, patch
from custom_components.adaptive_climate.managers.pwm_controller import PWMController

PWM_MODULE = "custom_components.adaptive_climate.managers.pwm_controller"


@pytest.fixture
def mock_thermostat():
    """Create a mock thermostat."""
    thermostat = MagicMock()
    thermostat.entity_id = "climate.test"
    return thermostat


class TestPWMControllerValveActuation:
    """Tests for PWM controller with valve actuation time."""

    def test_pwm_controller_accepts_valve_actuation_time(self, mock_thermostat):
        """PWMController accepts valve_actuation_time parameter."""
        controller = PWMController(
            thermostat=mock_thermostat,
            pwm_duration=900,
            difference=100,
            min_open_time=0,
            min_closed_time=0,
            valve_actuation_time=120.0,
        )
        assert controller is not None

    def test_pwm_controller_defaults_zero_valve_time(self, mock_thermostat):
        """PWMController defaults to zero valve actuation time."""
        controller = PWMController(
            thermostat=mock_thermostat,
            pwm_duration=900,
            difference=100,
            min_open_time=0,
            min_closed_time=0,
        )
        assert controller._valve_actuation_time == 0.0

    def test_calculate_adjusted_on_time_no_valve_delay(self, mock_thermostat):
        """With zero valve time, on-time matches base duty cycle."""
        controller = PWMController(
            thermostat=mock_thermostat,
            pwm_duration=900,
            difference=100,
            min_open_time=0,
            min_closed_time=0,
            valve_actuation_time=0.0,
        )

        time_on = controller.calculate_adjusted_on_time(
            control_output=50,
            difference=100,
        )

        # 50% of 900s = 450s
        assert time_on == 450.0

    def test_calculate_adjusted_on_time_with_valve_delay(self, mock_thermostat):
        """With valve delay, on-time is actuator_time + max(heat_duration, min_on_cycle)."""
        controller = PWMController(
            thermostat=mock_thermostat,
            pwm_duration=900,
            difference=100,
            min_open_time=0,
            min_closed_time=0,
            valve_actuation_time=120.0,
        )

        time_on = controller.calculate_adjusted_on_time(
            control_output=50,
            difference=100,
        )

        # 50% of 900s = 450s, plus full actuator time of 120s = 570s
        assert time_on == 570.0

    def test_calculate_adjusted_on_time_zero_output(self, mock_thermostat):
        """Zero control output produces zero on-time."""
        controller = PWMController(
            thermostat=mock_thermostat,
            pwm_duration=900,
            difference=100,
            min_open_time=0,
            min_closed_time=0,
            valve_actuation_time=120.0,
        )

        time_on = controller.calculate_adjusted_on_time(
            control_output=0,
            difference=100,
        )

        assert time_on == 0.0

    def test_calculate_adjusted_on_time_zero_difference(self, mock_thermostat):
        """Zero difference produces zero on-time."""
        controller = PWMController(
            thermostat=mock_thermostat,
            pwm_duration=900,
            difference=100,
            min_open_time=0,
            min_closed_time=0,
            valve_actuation_time=120.0,
        )

        time_on = controller.calculate_adjusted_on_time(
            control_output=50,
            difference=0,
        )

        assert time_on == 0.0

    def test_get_close_command_offset_returns_half_valve_time(self, mock_thermostat):
        """Close command offset is half the valve actuation time."""
        controller = PWMController(
            thermostat=mock_thermostat,
            pwm_duration=900,
            difference=100,
            min_open_time=0,
            min_closed_time=0,
            valve_actuation_time=120.0,
        )

        offset = controller.get_close_command_offset()
        assert offset == 60.0

    def test_get_close_command_offset_zero_when_no_valve_time(self, mock_thermostat):
        """Close command offset is zero when no valve actuation time."""
        controller = PWMController(
            thermostat=mock_thermostat,
            pwm_duration=900,
            difference=100,
            min_open_time=0,
            min_closed_time=0,
            valve_actuation_time=0.0,
        )

        offset = controller.get_close_command_offset()
        assert offset == 0.0

    def test_calculate_adjusted_on_time_various_duty_cycles(self, mock_thermostat):
        """Test adjusted on-time calculation for various duty cycles."""
        controller = PWMController(
            thermostat=mock_thermostat,
            pwm_duration=900,
            difference=100,
            min_open_time=0,
            min_closed_time=0,
            valve_actuation_time=120.0,
        )

        # 25% duty
        time_on = controller.calculate_adjusted_on_time(25, 100)
        assert time_on == 225.0 + 120.0  # 225s heat + 120s actuator

        # 75% duty
        time_on = controller.calculate_adjusted_on_time(75, 100)
        assert time_on == 675.0 + 120.0  # 675s heat + 120s actuator

        # 100% duty
        time_on = controller.calculate_adjusted_on_time(100, 100)
        assert time_on == 900.0 + 120.0  # 900s heat + 120s actuator

    def test_calculate_adjusted_on_time_respects_min_on_cycle(self, mock_thermostat):
        """Short duty cycles are extended to min_open_time."""
        controller = PWMController(
            thermostat=mock_thermostat,
            pwm_duration=900,
            difference=100,
            min_open_time=300,  # 5 minutes minimum
            min_closed_time=0,
            valve_actuation_time=120.0,
        )

        # Very small duty (5% = 45s) should be extended to min_on_cycle
        time_on = controller.calculate_adjusted_on_time(5, 100)
        assert time_on == 300.0 + 120.0  # min_on_cycle + actuator

        # Medium duty (20% = 180s) should be extended to min_on_cycle
        time_on = controller.calculate_adjusted_on_time(20, 100)
        assert time_on == 300.0 + 120.0  # min_on_cycle + actuator

        # Large duty (50% = 450s) exceeds min, so use calculated
        time_on = controller.calculate_adjusted_on_time(50, 100)
        assert time_on == 450.0 + 120.0  # calculated heat + actuator

    def test_set_transport_delay_updates_internal_state(self, mock_thermostat):
        """set_transport_delay updates internal transport delay."""
        controller = PWMController(
            thermostat=mock_thermostat,
            pwm_duration=900,
            difference=100,
            min_open_time=0,
            min_closed_time=0,
            valve_actuation_time=120.0,
        )

        controller.set_transport_delay(180.0)
        assert controller._transport_delay == 180.0

    def test_calculate_adjusted_on_time_includes_transport_delay(self, mock_thermostat):
        """Adjusted on-time includes transport delay + valve time + heat duration."""
        controller = PWMController(
            thermostat=mock_thermostat,
            pwm_duration=900,
            difference=100,
            min_open_time=0,
            min_closed_time=0,
            valve_actuation_time=120.0,
        )

        # Set transport delay (manifold pipes cold)
        controller.set_transport_delay(180.0)

        time_on = controller.calculate_adjusted_on_time(
            control_output=50,
            difference=100,
        )

        # 50% of 900s = 450s heat
        # + 180s transport delay
        # + 120s valve actuation
        # = 750s total
        assert time_on == 750.0

    def test_calculate_adjusted_on_time_zero_transport_delay(self, mock_thermostat):
        """Zero transport delay is ignored in calculation."""
        controller = PWMController(
            thermostat=mock_thermostat,
            pwm_duration=900,
            difference=100,
            min_open_time=0,
            min_closed_time=0,
            valve_actuation_time=120.0,
        )

        # No transport delay set (manifold already warm)
        controller.set_transport_delay(0.0)

        time_on = controller.calculate_adjusted_on_time(
            control_output=50,
            difference=100,
        )

        # 50% of 900s = 450s heat + 120s valve = 570s
        assert time_on == 570.0


@pytest.mark.asyncio
class TestPWMControllerEarlyValveClose:
    """Tests for early valve close command timing."""

    async def test_early_valve_close_with_valve_actuation_time(self, mock_thermostat):
        """Close command sent early by half valve actuation time."""
        import time
        from homeassistant.components.climate import HVACMode

        controller = PWMController(
            thermostat=mock_thermostat,
            pwm_duration=900,
            difference=100,
            min_open_time=0,
            min_closed_time=0,
            valve_actuation_time=120.0,
        )

        # Mock heater controller
        heater_controller = MagicMock()
        heater_controller.is_active = MagicMock(return_value=True)
        heater_controller.get_entities = MagicMock(return_value=["switch.heater"])
        heater_controller.async_turn_off = AsyncMock()
        heater_controller.async_turn_on = AsyncMock()

        # Mock callbacks
        get_cycle_start_time = MagicMock(return_value=time.monotonic())
        set_is_heating = MagicMock()
        set_last_heat_cycle_time = MagicMock()
        set_time_changed = MagicMock()
        set_force_on = MagicMock()
        set_force_off = MagicMock()

        # Control output 50% → 450s heat + 120s valve = 570s total on-time
        # Close command should be sent at 570s - 60s = 510s
        control_output = 50.0
        time_changed = time.monotonic()

        # Simulate time passing to exactly when close command should be sent
        # At 510 seconds, close command should fire
        await controller.async_pwm_switch(
            control_output=control_output,
            hvac_mode=HVACMode.HEAT,
            heater_controller=heater_controller,
            get_cycle_start_time=get_cycle_start_time,
            set_is_heating=set_is_heating,
            set_last_heat_cycle_time=set_last_heat_cycle_time,
            time_changed=time_changed - 510.0,  # 510 seconds have passed
            set_time_changed=set_time_changed,
            force_on=False,
            force_off=False,
            set_force_on=set_force_on,
            set_force_off=set_force_off,
        )

        # Verify close command was sent
        heater_controller.async_turn_off.assert_called_once()

    async def test_early_valve_close_no_actuation_time(self, mock_thermostat):
        """Without valve actuation time, close command at normal time."""
        import time
        from homeassistant.components.climate import HVACMode

        controller = PWMController(
            thermostat=mock_thermostat,
            pwm_duration=900,
            difference=100,
            min_open_time=0,
            min_closed_time=0,
            valve_actuation_time=0.0,
        )

        # Mock heater controller
        heater_controller = MagicMock()
        heater_controller.is_active = MagicMock(return_value=True)
        heater_controller.get_entities = MagicMock(return_value=["switch.heater"])
        heater_controller.async_turn_off = AsyncMock()
        heater_controller.async_turn_on = AsyncMock()

        # Mock callbacks
        get_cycle_start_time = MagicMock(return_value=time.monotonic())
        set_is_heating = MagicMock()
        set_last_heat_cycle_time = MagicMock()
        set_time_changed = MagicMock()
        set_force_on = MagicMock()
        set_force_off = MagicMock()

        # Control output 50% → 450s (no valve delay)
        # Close command should be sent at 450s (no early offset)
        control_output = 50.0
        time_changed = time.monotonic()

        # Simulate time passing to exactly 450 seconds
        await controller.async_pwm_switch(
            control_output=control_output,
            hvac_mode=HVACMode.HEAT,
            heater_controller=heater_controller,
            get_cycle_start_time=get_cycle_start_time,
            set_is_heating=set_is_heating,
            set_last_heat_cycle_time=set_last_heat_cycle_time,
            time_changed=time_changed - 450.0,
            set_time_changed=set_time_changed,
            force_on=False,
            force_off=False,
            set_force_on=set_force_on,
            set_force_off=set_force_off,
        )

        # Verify close command was sent
        heater_controller.async_turn_off.assert_called_once()

    async def test_early_valve_close_still_heating_before_offset(self, mock_thermostat):
        """Before close command offset, heater remains on."""
        import time
        from homeassistant.components.climate import HVACMode

        controller = PWMController(
            thermostat=mock_thermostat,
            pwm_duration=900,
            difference=100,
            min_open_time=0,
            min_closed_time=0,
            valve_actuation_time=120.0,
        )

        # Mock heater controller
        heater_controller = MagicMock()
        heater_controller.is_active = MagicMock(return_value=True)
        heater_controller.get_entities = MagicMock(return_value=["switch.heater"])
        heater_controller.async_turn_off = AsyncMock()
        heater_controller.async_turn_on = AsyncMock()

        # Mock callbacks
        get_cycle_start_time = MagicMock(return_value=time.monotonic())
        set_is_heating = MagicMock()
        set_last_heat_cycle_time = MagicMock()
        set_time_changed = MagicMock()
        set_force_on = MagicMock()
        set_force_off = MagicMock()

        # Control output 50% → 450s heat + 120s valve = 570s total
        # Close command at 510s
        # At 500s (before close command), heater should stay on
        control_output = 50.0
        time_changed = time.monotonic()

        await controller.async_pwm_switch(
            control_output=control_output,
            hvac_mode=HVACMode.HEAT,
            heater_controller=heater_controller,
            get_cycle_start_time=get_cycle_start_time,
            set_is_heating=set_is_heating,
            set_last_heat_cycle_time=set_last_heat_cycle_time,
            time_changed=time_changed - 500.0,  # 500s < 510s close time
            set_time_changed=set_time_changed,
            force_on=False,
            force_off=False,
            set_force_on=set_force_on,
            set_force_off=set_force_off,
        )

        # Verify heater stayed on (turn_on called, not turn_off)
        heater_controller.async_turn_on.assert_called_once()
        heater_controller.async_turn_off.assert_not_called()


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
):
    import time
    from homeassistant.components.climate import HVACMode

    await controller.async_pwm_switch(
        control_output=output,
        hvac_mode=HVACMode.HEAT,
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
        zone_set.report.assert_called_with("climate.test", "heat", 1350, ANY)

        await _switch(controller, _heater(), output=0.0)
        zone_set.report.assert_called_with("climate.test", "heat", 0, ANY)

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

        zone_set.report.assert_called_once_with("climate.test", "heat", 2700, ANY)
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
        zone_set.report.assert_called_with("climate.test", "heat", 0, ANY)

        await _switch(controller, heater, time_changed=time.monotonic() - 2700)
        heater.async_turn_on.assert_awaited()
        zone_set.may_start.assert_not_called()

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
