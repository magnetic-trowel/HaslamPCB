# Residual current module, 6 mA DC / 30 mA AC, for a wallbox

**Need:** plug-in daughterboard that tells our charger to open its contactor when current leaks to earth. Must see smooth DC.

**Primary:** up to four insulated conductors (three phases and neutral, 32 A rms each, 5 mm over insulation) threaded through one toroid mounted on this board. No mains copper on the PCB. We wind the core ourselves; nanocrystalline, about 25 mm outside, 20 mm inside. Sensing method, windings and drive are yours.

**Trip limits, -25 to +70 °C:**
- DC, either polarity: between 4 and 6 mA, within 100 ms at 6 mA
- AC 50/60 Hz: between 20 and 30 mA rms, within 40 ms at 30 mA
- 32 A balanced load, any phase count: no trip

**Main board side:** one header. 12 V ±5 % in, 100 mA max. Separate DC and AC trip outputs, 3.3 V compatible; an unpowered or unplugged module, or a broken winding, must read as tripped; tell us what pull our side needs. Test input injects a simulated fault through its own winding, never into the real conductors (that trips the RCD upstream).

**Known trouble:** 5 mA against 32 A is about 160 ppm, so where the wires sit in the hole matters. The contactor coil is 40 mm away. A real short can leave the core magnetised; limits must still hold afterwards.

Trip levels adjustable. MCU optional.
