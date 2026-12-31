# PID Control (`pid_controller/__init__.py`)

Output = P + I + D + E - F, clamped to [out_min, out_max] (0 to 100 % heating, -100 to 0 % cooling).

**I above setpoint:** a positive integral above setpoint can drain fast: `Ki × error` is multiplied by the heating type's decay multiplier (floor 3.0, radiator 2.0) and the integral decays by `exp(-dt / tau)` (floor tau 0.18 h, radiator 0.12 h). In heating this only runs while the drain is armed. A setpoint change in either direction arms it (a lowered setpoint, such as a night setback, can leave the room above it with the old holding integral), and so does the room falling more than 2 × `cold_tolerance` below setpoint. It disarms once the room has been above setpoint and is back at least 0.15 °C below it, or 3 h after the room first came within 0.15 °C of setpoint, whichever comes first. Falling back 0.25 °C or more below without having been above restarts those 3 h. A crossing during a steady hold therefore keeps the integral, which carries most of the holding output, so the room does not sag for hours after it. The armed state is not saved and OFF clears it; the first calc after start or OFF does not arm on the setpoint. The untuned-zone safety net only changes the multiplier while this drain runs. In cooling the drain always runs.

**E (outdoor):** `Ke × (setpoint - outdoor) + Ke_wind × wind × (setpoint - outdoor)`. Above setpoint it fades out linearly over `cold_tolerance` and reaches 0 at setpoint + `cold_tolerance`, where the tolerance clamp takes over (no heating output beyond it).

**F (feedforward):** thermal-coupling compensation, subtracted from the output.
