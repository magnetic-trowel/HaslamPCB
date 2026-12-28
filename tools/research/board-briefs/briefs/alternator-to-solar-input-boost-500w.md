# 500 W boost from van alternator to a power station's solar input

Portable power stations charge slowly from a 12 V socket but quickly through their solar input, which wants 12 to 60 V. Van owners use cheap boost modules. One reportedly managed 450 W at about 80 % efficiency, with capacitors at 100 °C, and could not be switched off. I want one that lasts for years.

**Input.** 11 to 15 V at the terminals through a fuse and several metres of heavy cable. Full power at 12.5 V is about 43 A. Never draw more than 45 A; let the output fall instead. Expect cranking dips and a suppressed load dump of 35 V for 400 ms. Someone will connect it backwards; that may cost a fuse, not the board.

**Output.** 500 W continuous, set by the installer anywhere from 30 to 48 V, with an adjustable current limit up to 17 A. It must never pass 58 V, even when the plug is pulled at full load; the power station dies at 60. A shorted output must do no damage.

The load is a solar tracker. It pulls harder until the voltage sags, then backs off, and against a stiff supply it hunts or trips. Give the output a knee it can settle on.

**Starting and stopping.** It should run only with the engine on. There is an ignition wire, but people leave it on while parked, so battery voltage counts too. Smart alternators drop to 12.3 V while driving, and the cable loses a few hundred millivolts at full current, so a single threshold will misjudge or cycle. If in doubt, stop: a flat starter battery is worse than slow charging. Off means under 1 mA from the battery and nothing at the output.

**Heat.** No fan. At 94 % efficiency, which is my minimum at 12.5 V in and 45 V out, 32 W has to leave through a metal panel that may already be at 55 °C. No capacitor should run above 85 °C; that is where the cheap ones die.

The van's radio should still work. Phase count, controller, whether there is a microcontroller, and how the board meets the panel are yours to choose. Two status LEDs are enough.
