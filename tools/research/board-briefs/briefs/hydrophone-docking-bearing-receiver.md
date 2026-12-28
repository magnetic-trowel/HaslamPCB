# Four-channel hydrophone receiver for homing on a dock pinger

Hi,

A small underwater vehicle has to find its charging dock by sound. This board listens to the dock's pinger on four hydrophones and tells the main computer which way to steer. We are a university team.

## What it hears

The pinger sends a single tone, 4 ms long, once a second. The frequency is fixed for a given dive, somewhere between 25 and 40 kHz. Four piezo hydrophones sit in a square on the nose, 18 mm between neighbours, which keeps us under half a wavelength at 40 kHz. Each is about 3.4 nF and comes in on 1.5 m of thin screened cable.

At the far end of our range, about 50 m, we expect roughly 50 µV rms from each element. At 0.3 m from the dock it is around 10 mV. Pool walls send echoes a millisecond or so behind the direct sound, so the start of each ping is the part to trust and a channel still recovering from overload is no use.

## What we need back

Bearing in both axes, good to 2 degrees when the pinger is within 30 degrees of straight ahead. At 25 kHz, 2 degrees is just under 4 degrees of phase between neighbouring elements, or about 0.4 µs. The electronics should use no more than a quarter of that, from 5 to 35 °C and at any signal level in that range. Our last receiver, with sharp analogue filters, was lovely on the bench and wandered by several degrees once the hull cooled.

Please find a way to check channel matching without taking the head off.

## The neighbours

The board shares a sealed tube with six brushless thruster controllers. They switch at about 24 kHz, so the fundamental sits just under our band and the second harmonic just above it. Motor leads pass close to the hydrophone cables. We need input noise below 2 µV rms across the band with the thrusters off. With them running we accept some loss of range, but not false bearings, so each result should carry a quality figure.

## Connections and power

- Four hydrophone inputs on small locking connectors, two conductors plus screen each.
- USB to the vehicle's Linux computer, 30 cm away. Bearing, level and quality for each ping within 100 ms, plus raw four-channel captures of at least 10 ms on request.
- Supply from the vehicle battery, a four-cell lithium pack: 12 to 16.8 V, dipping to 10 V when the thrusters start and carrying their switching noise. Under 2 W, please, as the tube has no airflow.

USB ground and battery ground meet again at the computer, by way of the same wiring that feeds the thrusters. Please consider what that loop does to a 50 µV signal.

## Fitting it in

It slides onto a rail in a 75 mm bore tube, so 60 mm wide by 120 mm long at most, with nothing taller than 15 mm. Hydrophones enter at the front end, power and USB at the rear. It gets opened at the poolside, so inputs will be touched by wet hands and plugged in live.

## Your call

Preamplifier type, converter, sample rate, how much filtering is analogue and the processor are all up to you. We write the firmware, so something with a free toolchain please. Transmitting, ranging and the pinger itself are not part of this job.
