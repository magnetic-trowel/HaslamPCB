# Filament and anode supply for a six-tube VFD clock

My college project is a clock with six IV-11 tubes, the Soviet single-digit vacuum fluorescent type. The logic board, with its segment switches, already works. What I'm missing is a supply that turns 5 V from a USB-C phone charger into the two odd voltages the tubes want.

**Filaments.** Each needs 1.5 V at 100 mA, and all six are wired in parallel, so 0.6 A. I want every one between 1.4 and 1.6 V RMS, measured at the output terminals. I have already turned one tube into a very brief light bulb with 5 V. If a filament burns out, the other five must not see their voltage rise. The tubes are old stock I can't easily replace, and a cold filament has a fraction of its hot resistance, so please warm them gently over about half a second.

**Anodes.** 25 V above the filament, up to 120 mA with every segment lit. The display is not multiplexed. The load moves between about 30 and 120 mA as the digits change, and the brightness of the other digits shouldn't follow it.

**The part I find confusing.** In these tubes the filament is also the cathode, so all the anode current comes back through it. My segment switches pull an unlit segment down to ground, and the grids stay on all the time. On my breadboard the filament sat at ground too, and unlit segments glowed faintly in a dark room. They should be completely black. One end of a digit also shouldn't look brighter than the other. People argue about AC or DC for the filament; I'll take whichever you can justify.

I'd like a logic input that turns off the anodes at night while the filaments stay warm. The anode supply should also stay off until the filaments are hot.

I estimate about 1.1 A from the charger. If it's plugged into a port that doesn't offer 1.5 A, it should stay off and light an LED.

It lives in a closed wooden case, on a bedside table, so no whine. Screw terminals to the tubes. I can solder 0805 parts by hand.
