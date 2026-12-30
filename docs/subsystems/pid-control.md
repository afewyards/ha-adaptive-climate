# PID Control (`pid_controller/__init__.py`)

Output = P + I + D + E - F, clamped to [out_min, out_max] (0 to 100 % heating, -100 to 0 % cooling).

**P:** `Kp × error`, with error = setpoint - temperature, computed fresh on every calc, including the first one after start, restore or OFF. It keeps no state and is not restored. Above setpoint the error is negative, so in cooling P adds cooling demand. P is 0 while the PID is in OFF mode.

A setpoint change moves the output at once by `Kp × Δsetpoint`: +2 °C at floor Kp 3.8 is about +8 %. A manual increase also gets the integral boost (see setpoint-feedforward, 15 % for floor heating with the integral below 30 %), so the two stack to about +23 % right after the change. P shrinks as the room warms; the boost stays in the integral until it is worked off. A decrease steps P down the same way and decays the integral.

**I:** `Ki × error × dt` in %/(°C·h). The integral has its own bounds, `[out_min - E - F, out_max - E + F]`; P is not part of them, and the final output clamp handles P pushing the sum past a limit. Integration stops while the last output is saturated and the error pushes further into saturation. That includes P alone holding the output at a limit, so the integral does not wind up behind a large P, and a large negative P above setpoint leaves the integral where it is. Boost, decay, scale, restore and bumpless transfer re-apply the same bounds. Bumpless transfer after OFF sets I = last output - P - E + F, with P already computed for that calc.

**I above setpoint:** a positive integral above setpoint can drain fast: `Ki × error` is multiplied by the heating type's decay multiplier (floor 3.0, radiator 2.0) and the integral decays by `exp(-dt / tau)` (floor tau 0.18 h, radiator 0.12 h). In heating this only runs while the drain is armed. A setpoint change in either direction arms it (a lowered setpoint, such as a night setback, can leave the room above it with the old holding integral), and so does the room falling more than 2 × `cold_tolerance` below setpoint. It disarms once the room has been above setpoint and is back at least 0.15 °C below it, or 3 h after the room first came within 0.15 °C of setpoint, whichever comes first. Falling back 0.25 °C or more below without having been above restarts those 3 h. A crossing during a steady hold therefore keeps the integral, which carries most of the holding output, so the room does not sag for hours after it. The armed state is not saved and OFF clears it; the first calc after start or OFF does not arm on the setpoint. The untuned-zone safety net only changes the multiplier while this drain runs. In cooling the drain always runs.

**D:** `-Kd × Δmeasurement / dt` in %/(°C/h), EMA-filtered. I and D freeze on calls less than 5 s apart; P still follows the error.

**E (outdoor):** `Ke × (setpoint - outdoor) + Ke_wind × wind × (setpoint - outdoor)`. Above setpoint it fades out linearly over `cold_tolerance` and reaches 0 at setpoint + `cold_tolerance`, where the tolerance clamp takes over (no heating output beyond it).

**F (feedforward):** thermal-coupling compensation, subtracted from the output.

## Physics init (`adaptive/physics.py`)

Ki and Kd come from per-type reference points interpolated by tau (outside the table Ki ∝ 1/tau, Kd ∝ tau). `Kp = 0.5 × Ki × tau`: on a constant error, P gives half of what the integral builds over one tau. Power density and supply temperature scale Kp and Ki together by one factor, clamped to 0.25 to 4×. Kd is not scaled.

| Type | Kp at reference tau (h) |
|------|-------------------------|
| floor_hydronic | 3.2 (2), 3.8 (4), 3.9 (6), 4.0 (8) |
| radiator | 2.25 (1.5), 3.0 (3), 3.25 (5) |
| convector | 3.0 (1), 5.0 (2.5), 5.6 (4) |
| forced_air | 3.0 (0.5), 6.0 (1.5), 8.25 (3) |

Outside the table Kp stays at the nearest end value, because Ki × tau is constant there. Cooling init scales Kp and Ki by the same factor, so the same relation holds.

**Limits (`PID_LIMITS`):** learned Kp stays within 0.2 to 40 (below every physics Kp, above the largest physics Kp at 4× scaling).

## Upgrade from the pulse-P law

Before P acted on the error it was a one-tick pulse on the measurement change, and Kp was roughly ten times smaller. A saved state without the `proportional` attribute comes from that version. On the first start after the upgrade the heating Kp is reset once to the zone's physics value; Ki, Kd and Ke are kept, the change is recorded in pid_history as `kp_migration`, and one INFO line logs the old and new Kp. Every state saved after that carries `proportional`, so it does not run again. The learning baseline is taken from the gains after restore, so the drift clip follows the new Kp. Zones without `area_m2` keep their Kp. The zone's heating cycle history is cleared at the same time, because cycles recorded with the old Kp say nothing about the new loop, so learning starts collecting again. `rollback_pid` is refused while the reset is the latest history entry: the entry before it holds an old-scale Kp.

Restore ends with the gains of the zone's current HVAC mode on the controller: gains changed for the other mode (for example cooling gains from cooling history while the zone heats) are stored but not applied.
