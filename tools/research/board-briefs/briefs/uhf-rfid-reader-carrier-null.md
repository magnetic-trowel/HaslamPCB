# UHF RFID reader core that puts up with a bad antenna

Hi,

I need a reader board designed. We build tool cabinets and laundry-room counters and want one RAIN (EPC Gen2) reader core for both. Commercial modules work nicely on the bench. Then we fit a cheap flat antenna behind a steel drawer, the match goes to pieces, and half the tags vanish.

## The actual problem

The reader transmits its carrier the whole time it listens. At 1 W (30 dBm) into an antenna with 10 dB return loss, 20 dBm comes straight back, while the tag replies we care about are down around -70 dBm. Our antennas can be as poor as 6 dB return loss, at any phase, and both change when somebody opens a drawer.

So I want an adjustable cancellation path on the board: take a sample of our own carrier, set its amplitude and phase, and subtract the reflection before it reaches the receiver. It needs:

- at least 25 dB of extra suppression anywhere in the band and at any reflection phase, down to that 6 dB case
- a way for the firmware to measure what is left, so it can hunt for the null
- a complete re-tune in under 5 ms, because we hop channels and drawers move

Target: read a -70 dBm reply at the SMA with a 10 dB antenna at full power, and lose no more than 6 dB of that with a 6 dB antenna.

## Radio

- One antenna on an SMA, used for both transmit and receive. It must survive being left open or shorted at full power.
- Up to 30 dBm at the SMA, adjustable down to 15 dBm in 1 dB steps or finer.
- One board layout, two builds: 865-868 MHz for Europe, 902-928 MHz for the US. Only fitted parts differ, and the firmware must be able to tell which build it is on.
- We'll supply ST25RU3993 reader chips, since our protocol code is written for them. They only make about 20 dBm themselves, so an external power amplifier is needed.

## Host and power

An STM32 or similar runs the reader chip and the null search. The host talks over either USB-C (full speed) or a 3.3 V UART on a locking connector.

Main power is 12 V ±10 % from the cabinet supply on that locking connector, up to 1 A. It's shared with solenoid locks, so expect dips and spikes. With only USB connected, the board should enumerate and take new firmware but never key the transmitter, which takes 5 W or so.

## Living conditions

Laundry rooms reach 50 °C, and stock-taking keeps the carrier on for minutes on end. The amplifier throws away about twice what it radiates, and as the radio section warms, a deep null walks away. The case is closed plastic, no fan. We can offer an aluminium base plate under the board to take heat, so keep the underside flat. Aim for 80 x 50 mm or less, with the SMA on one short end and the host connectors on the other.

Any ripple from the converters lands on the carrier as sidebands, right where tag replies sit. Please also leave us a way to fit a shield over the radio.

How you separate transmit and receive (coupler, circulator, something else) and how you build the adjustable vector is up to you. We handle certification and antennas.
