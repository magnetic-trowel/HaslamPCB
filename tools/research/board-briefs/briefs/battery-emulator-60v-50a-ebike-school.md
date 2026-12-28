# Fake battery for our e-bike and scooter repair bench

Trying out a repaired motor controller at our school means keeping charged packs around, and we want to stop. This board should behave like a pack: 12 to 60 V, 50 A out, and also 50 A back in when the motor brakes.

It runs from a 75 V, 45 A bench supply that cannot take current back. Returned energy is burned in our external 2 ohm brake resistor, with the 75 V bus never going above 82 V.

A laptop sets pack voltage, state of charge and internal resistance (20 to 100 milliohm) over isolated USB. CAN, 500 kbit/s, imitates the pack's BMS. Under a current step, the terminal voltage should reach what a real pack would show within 200 µs, and pass through zero current without a glitch. Controllers bring their own millifarad of input capacitors and 10 to 20 kHz ripple, and must connect without a spark.

Students will wire things wrongly. A failed transistor must not put 75 V on a 36 V controller: disconnect before the output is 5 V above what the emulated pack would show. A big red button cuts the output without software.

Expect about 125 W of heat; a heatsink and fan can cover one whole face. Budget covers two prototypes before term starts, so please use stocked parts. Six phases seems right to us, but we'll listen.
