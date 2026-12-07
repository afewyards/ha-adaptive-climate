"""P = Kp * error, and how it interacts with the integral, anti-windup and the output clamp."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "custom_components" / "adaptive_climate"))

from pid_controller import PID


def _pid(**kwargs):
    params = {"kp": 4.0, "ki": 1.9, "kd": 0.0, "out_min": 0, "out_max": 100}
    params.update(kwargs)
    return PID(**params)


def _run(pid, readings, set_point=21.0, **calc_kwargs):
    """Feed one reading per minute; return the outputs."""
    outputs = []
    last = None
    for step, reading in enumerate(readings):
        t = step * 60.0
        output, _ = pid.calc(reading, set_point, input_time=t, last_input_time=last, **calc_kwargs)
        last = t
        outputs.append(output)
    return outputs


class TestProportionalLaw:
    def test_p_is_kp_times_error_from_the_first_calc(self):
        pid = _pid()
        pid.calc(20.0, 21.5, input_time=0.0, last_input_time=None)
        assert pid.proportional == pytest.approx(6.0)

        pid.calc(20.4, 21.5, input_time=60.0, last_input_time=0.0)
        assert pid.proportional == pytest.approx(4.4)

    def test_setpoint_increase_steps_output_by_kp_times_change(self):
        pid = _pid()
        pid.integral = 25.0
        before, _ = pid.calc(20.0, 20.0, input_time=0.0, last_input_time=None)
        after, _ = pid.calc(20.0, 22.0, input_time=1.0, last_input_time=0.0)
        assert after - before == pytest.approx(8.0)

    def test_p_is_zero_in_off_mode(self):
        pid = _pid()
        pid.calc(19.0, 21.0, input_time=0.0, last_input_time=None)
        pid.mode = "OFF"
        pid.calc(19.0, 21.0, input_time=60.0, last_input_time=0.0)
        assert pid.proportional == 0.0

    def test_cooling_demand_from_p_above_setpoint(self):
        pid = _pid(out_min=-100, out_max=0)
        output, _ = pid.calc(23.0, 21.0, input_time=0.0, last_input_time=None)
        assert pid.proportional == pytest.approx(-8.0)
        assert output == pytest.approx(-8.0)


class TestSensorSpike:
    """A single bad sample moves the output for that sample only."""

    @pytest.mark.parametrize("kp", [4.0, 10.0])
    @pytest.mark.parametrize("spike", [15.0, -15.0])
    def test_output_and_integral_return_after_spike(self, kp, spike):
        pid = _pid(kp=kp)
        pid.integral = 25.0
        outputs = _run(pid, [21.0] * 5 + [21.0 + spike] + [21.0] * 5)

        assert outputs[4] == pytest.approx(25.0)
        # One minute of integration at the spike error is all that sticks
        assert outputs[6] == pytest.approx(25.0, abs=1.0)
        assert outputs[-1] == pytest.approx(outputs[6])
        assert pid.integral == pytest.approx(25.0, abs=1.0)


class TestIntegralBounds:
    def test_integral_and_output_stay_in_bounds_with_e_and_f(self):
        pid = _pid(ki=50.0, ke=0.5, ke_wind=0.0)
        pid.set_feedforward(10.0)
        readings = [15.0] * 60 + [21.2] * 600 + [26.0] * 60 + [21.0] * 60
        last = None
        for step, reading in enumerate(readings):
            t = step * 60.0
            output, _ = pid.calc(reading, 21.0, input_time=t, last_input_time=last, ext_temp=5.0)
            last = t
            assert 0.0 <= output <= 100.0
            assert pid.integral >= pid.out_min - pid.external - pid.feedforward
            assert pid.integral <= pid.out_max - pid.external + pid.feedforward

    def test_large_negative_p_leaves_the_integral_alone(self):
        pid = _pid(kp=20.0)
        pid.integral = 25.0
        _run(pid, [21.0] + [25.0] * 120)
        # The first hot sample integrates once; after that the output sits at 0 and integration stops
        assert 24.0 < pid.integral <= 25.0


class TestAntiWindup:
    def test_integral_holds_while_p_alone_saturates_output(self):
        pid = _pid(kp=40.0)
        pid.integral = 10.0
        outputs = _run(pid, [16.0] * 60)
        assert outputs == [100.0] * 60
        assert pid.integral == 10.0

        output, _ = pid.calc(20.8, 21.0, input_time=3600.0, last_input_time=3540.0)
        assert output == pytest.approx(10.0 + 40.0 * 0.2)


def _run_room(setpoint_at, outdoor_at, hours, kp=3.8):
    """First-order floor-heated room under the real controller, 60 s steps, 0.1 °C sensor."""
    tau_h, rise_at_full = 4.0, 32.0
    pid = PID(
        kp=kp,
        ki=1.9,
        kd=2.5,
        out_min=0,
        out_max=100,
        cold_tolerance=0.5,
        hot_tolerance=0.5,
        derivative_filter_alpha=0.05,
        integral_decay_multiplier=3.0,
        integral_exp_decay_tau=0.18,
        heating_type="floor_hydronic",
    )
    pid.set_auto_apply_count(1)
    room = setpoint_at(0.0)
    pid.integral = (room - outdoor_at(0.0)) / rise_at_full * 100
    trace = []
    last = None
    for step in range(int(hours * 60)):
        t = step * 60.0
        h = t / 3600
        setpoint, outdoor = setpoint_at(h), outdoor_at(h)
        output, _ = pid.calc(round(room, 1), setpoint, input_time=t, last_input_time=last)
        last = t
        room += (60 / 3600) * ((outdoor - room) + rise_at_full * output / 100) / tau_h
        trace.append((h, setpoint, room, output))
    return trace


class TestClosedLoop:
    def test_slow_outdoor_decline_stays_stable(self):
        trace = _run_room(lambda _h: 21.0, lambda h: 8.0 - 8.0 * min(h, 24.0) / 24.0, hours=48)

        assert all(0.0 <= out <= 100.0 for _, _, _, out in trace)
        assert max(abs(room - sp) for _, sp, room, _ in trace) < 0.8
        assert max(abs(room - sp) for h, sp, room, _ in trace if h >= 36) < 0.6

    def test_setback_and_recovery_stays_stable(self):
        trace = _run_room(lambda h: 19.0 if 4 <= h < 12 else 21.0, lambda _h: 8.0, hours=24)

        assert all(0.0 <= out <= 100.0 for _, _, _, out in trace)
        recovered = next(h for h, sp, room, _ in trace if h >= 12 and room >= sp - 0.3)
        assert recovered - 12 < 6
        assert max(room - sp for h, sp, room, _ in trace if h >= 12) < 0.3
        assert max(abs(room - sp) for h, sp, room, _ in trace if h >= 16) < 0.5

    def test_setback_with_high_kp_does_not_surge(self):
        trace = _run_room(lambda h: 18.0 if h >= 4 else 21.0, lambda _h: 13.0, hours=12, kp=20.0)

        before = [out for h, _, _, out in trace if h < 4][-1]
        assert before == pytest.approx(25.0, abs=0.5)
        assert max(out for h, _, _, out in trace if h >= 4) <= before


def test_hvac_off_zeroes_the_published_p():
    from custom_components.adaptive_climate import climate as climate_module
    from custom_components.adaptive_climate import pid_controller

    thermostat = climate_module.AdaptiveThermostat.__new__(climate_module.AdaptiveThermostat)
    thermostat._pid_controller = pid_controller.PID(kp=4.0, ki=2.0, kd=0.0, out_min=0, out_max=100)
    thermostat._p = 4.0
    thermostat._output_min = 0
    thermostat._min_out = 0
    thermostat._max_out = 100
    thermostat._gains_manager = None

    thermostat.set_hvac_mode(climate_module.HVACMode.OFF)

    assert thermostat._p == 0.0


def test_mode_switch_puts_that_modes_gains_on_the_controller():
    from custom_components.adaptive_climate import climate as climate_module
    from custom_components.adaptive_climate import pid_controller
    from custom_components.adaptive_climate.const import PIDGains
    from custom_components.adaptive_climate.managers.pid_gains_manager import PIDGainsManager

    thermostat = climate_module.AdaptiveThermostat.__new__(climate_module.AdaptiveThermostat)
    thermostat._pid_controller = pid_controller.PID(kp=4.0, ki=2.0, kd=1.0, out_min=0, out_max=100)
    thermostat._hvac_mode = climate_module.HVACMode.HEAT
    thermostat._output_clamp_low = 0
    thermostat._output_clamp_high = 100
    thermostat._gains_manager = PIDGainsManager(
        thermostat._pid_controller,
        PIDGains(kp=4.0, ki=2.0, kd=1.0, ke=0.0),
        PIDGains(kp=6.0, ki=3.0, kd=0.5, ke=0.0),
        get_hvac_mode=lambda: thermostat._hvac_mode,
    )

    thermostat.set_hvac_mode(climate_module.HVACMode.COOL)
    assert (thermostat._pid_controller._Kp, thermostat._pid_controller.ki) == (6.0, 3.0)

    thermostat.set_hvac_mode(climate_module.HVACMode.HEAT)
    assert (thermostat._pid_controller._Kp, thermostat._pid_controller.ki) == (4.0, 2.0)
