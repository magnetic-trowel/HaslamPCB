# XY deflection amplifier for a 9-inch vector monitor

Hi,

Here is the yoke driver we talked about. I'm putting an Asteroids-style game board into a small cabinet with a 9-inch tube from an old home vector console. The console's own deflection amplifier is an audio chip good for about 20 kHz, and it rounds off every corner and letter. I'd like a replacement board that turns the X and Y voltages into yoke current quickly enough to keep them sharp.

## What it drives

Two yoke windings, X and Y, each about 0.45 mH and a few ohms, on half a metre of wire. Full deflection is 1.1 A either way.

- Full swing, edge to edge: 130 µs or better, even with the rails down at 12 V.
- Small moves: at least 200 kHz bandwidth, 300 kHz if it stays stable. I mean at about 10 mA peak of yoke current; I know the rails can't push large signals through that inductance so quickly.
- Little overshoot. Ringing shows up as hooks on the ends of letters.

A builder who tried this found 50 kHz just usable and 200 kHz good. He also found that ordinary power op-amps couldn't slew the yoke voltage fast enough, so please don't assume one will do.

## What feeds it

X and Y arrive on two RCA jacks over a metre of cable. Game boards vary, so each axis needs gain and centring trimmers that cover 2 to 16 V peak to peak. A small adjustable compression near the edges would be welcome, because this tube pincushions, more in X than in Y.

Power comes from the monitor chassis: plus and minus 12 to 15 V, unregulated, with about a volt of mains ripple. Expect up to 2.2 A from one rail when the beam sits in a corner.

## Protecting the tube

If the beam stops moving it burns the phosphor in seconds. I want a spot killer that watches the actual yoke current, not the inputs. If either axis stays still for about 50 ms, or either rail fails, it releases an open-collector "beam permitted" output to the high-voltage board, which pulls it up to 5 V through a few kilohms. A dead amplifier or an unplugged cable must also mean no beam.

## Where I'd expect trouble

The yoke sits inside the feedback loop, so its inductance and stray capacitance decide whether the thing is stable. The current is measured as a small voltage in the same ground that carries an amp back from the yoke. If those mix, or if X return current gets into Y, the picture bends.

Heat is the other one. Allow roughly 15 W in normal play and 26 W with the beam parked in a corner. The output transistors should sit along one edge so I can bolt them to an aluminium plate. The cabinet reaches 45 °C.

## Practical bits

- 100 x 80 mm at most, to fit the side panel beside the high-voltage board.
- Screw terminals or locking connectors for yoke and power. Someone will unplug the yoke while it's running, and that must do no damage.
- Test points for both yoke currents.
- No microcontroller, please. I'd like it repairable in twenty years, so through-hole output devices, and two layers if you can.

The amplifier parts and loop design are up to you. The high-voltage supply and brightness circuit stay as they are.

Thanks!
