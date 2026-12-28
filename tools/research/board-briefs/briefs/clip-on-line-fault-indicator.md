# Self-powered fault indicator that clips onto an 11 kV line

## The job

When a feeder trips at night on our rural 11 kV, 50 Hz network, a crew drives long spurs looking for the fault. I want a unit clamped to the conductor at each junction that tells us "the fault current went past me". Nobody should have to touch it again for ten years, so no batteries.

## How it lives

The whole circuit floats at line potential with no wires to anything else. So 11 kV never appears across the board, but it sits in a strong electric field with lightning nearby, and any high-impedance node will pick up both.

Our mechanical supplier makes the housing and a split core of about 2 cm² that closes around the line. You choose the turns. The board slides into a plastic hood under the conductor and can be at most 90 x 55 mm. Inside it sees -20 °C in winter, 70 °C in summer sun, and condensation.

## Power

The core is the only energy source. Line current ranges from about 5 A on a quiet night to 200 A, and a fault can reach 8 kA for a full second, with the first peak near 20 kA. It should run and charge from 10 A upward, where I'd guess you can collect around 10 mW. Below that it may stop charging, but must still catch a fault.

The awkward part: the winding that starves at 10 A will push hundreds of times more current into your board during the very event we bought it for. It must survive repeatedly without cooking or resetting.

## Deciding it was a fault

- See a fault lasting a single cycle, 20 ms.
- Trip on a sudden rise above recent load, settable from 100 A to 1000 A. Within 10 % of the setting is fine, but it must trip just as surely at 8 kA, where the harvesting core may not tell the truth.
- Ignore the magnetising inrush when a line is switched back on.
- Report only once the line is really dead. A healthy spur can be nearly idle, so low current isn't proof; it also needs to sense line voltage from the electric field.

Our neutral is earthed through a low resistance, so earth faults are large enough to see.

## After the line dies

From storage alone, for four hours, it should:

- send the fault report within 30 seconds, and repeat it a few times;
- send a short status every 15 minutes;
- if it saw the fault, flash a bright LED every five seconds until the line is live again.

I make that somewhere around 7 J, but check me. After a long outage it should be ready again within two hours at 10 A. Storage parts age quickly when hot, so size for the tenth summer.

The radio is LoRa at 868 MHz, 14 dBm, to our own gateways up to 5 km away. Our firmware person prefers the STM32WLE5. The antenna must fit under the hood, and it will sit beside a thick conductor and a steel core.

## Yours to decide

How to tame the winding, how to measure the current, what to store energy in, and the board outline inside that envelope. We need some way to set the threshold before it goes up the pole. We'll do the clamp and high-voltage tests.
