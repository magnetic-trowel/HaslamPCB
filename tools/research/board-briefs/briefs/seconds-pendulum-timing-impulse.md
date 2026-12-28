# Timing and impulse board for a seconds pendulum

The physics department's old observatory clock has lost its escapement. What remains is a one-metre pendulum with an invar rod and a 6 kg bob, in a glazed case bolted to a pier. Our student society wants to keep it swinging with an occasional magnetic nudge, measure each pass properly, and drive a dial on the wall. Budget is about 70 dollars each for five boards.

The board mounts at the bottom of the case, under the bob. A thin flag, 3 mm wide, hangs from the bob and swings 21 mm either side of centre through a slot in the board, crossing the middle once per second. We want each pass timed to about 1 µs, noise and short-term wander together, against a 10 MHz signal from the lab's GPS-disciplined oscillator. That arrives on a BNC as anything from a 1 V peak-to-peak sine to a 3.3 V square wave. If it disappears, carry on with an on-board oscillator and mark the data.

At our swing of 1.2 degrees each side, the flag moves at only 65 mm/s. It takes several milliseconds to cover a half-millimetre beam, and 1 µs is 65 nanometres of travel. So the "edge" is really a slow ramp, and anything that changes the light level or the trip point moves the time: the LED warming up, sunlight through the glass, 100 Hz room lights, a dip on the supply. The flag blocks the beam for about 46 ms, and that interval tells us the amplitude.

The nudge is the other half of the problem. A magnet under the bob, magnetised along the swing, passes over our coil, roughly 150 ohms and 100 mH, mounted beside the slot and wired to the board. The pendulum is least disturbed by a push at the centre of its swing, which is exactly when the flag is in the beam. We expect pulses of 20 to 35 ms at up to 30 mA, only when the amplitude has sagged, once or twice a minute. The amplitude should stay within 0.5 %, and each push should deliver the same charge within 1 % whether the coil is cold or warm. Passes with a push must not read differently from passes without one because of the electronics. The pendulum's own reaction is what we study.

It also needs:

- air temperature, to 0.01 °C resolution, plus humidity and pressure to 0.1 hPa, read as the air in the case and not as the warmth of the board
- a socket for a second temperature probe, type up to you, on the rod with half a metre of cable
- one line logged per pass to a removable memory card, a year at a time, and the same line live over USB
- an isolated contact closing for 100 ms every second to step the dial, which has its own 24 V supply and draws 200 mA through a coil

Power is a 12 V plug-in adapter. The building loses mains now and then, so a lithium cell should keep the timing and nudging going for 12 hours. The cell can live outside the case.

Heat matters: warm air rising from the board pushes on the bob. Keep the total inside the case under half a watt, and don't let recharging after a power cut break that by more than double.

We would like the boards assembled. No Wi-Fi, please.
