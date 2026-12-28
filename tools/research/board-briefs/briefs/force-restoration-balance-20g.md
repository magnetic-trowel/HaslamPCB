# Controller for a 20 g force-restoration balance

A row of analytical balances is beyond a school chemistry budget, so our workshop has built the mechanical half of one: a lever on crossed flexures, with a pan at one end and a voice coil at the other. This board has to hold the lever still and tell us how much coil current that takes.

The target is 20 g capacity with 0.1 mg readability, one part in 200,000. Repeated weighings of the same object should agree to 0.1 mg (one standard deviation), the reading should settle within 3 seconds of putting something down, and linearity should be within 0.3 mg. We calibrate against a 20 g reference weight at the start of a session and tare before each weighing, so long-term absolute accuracy isn't needed. Staying put for five minutes is.

## The mechanics you're given

| | |
|---|---|
| Coil | 110 ohm at 20 °C, copper, about 5 mH, rides on the lever |
| Force | about 4.5 N per amp, referred to the pan |
| Counterweight | set for balance with 10 g on the pan |
| Normal current | about -22 mA with an empty pan, +22 mA at 20 g |
| Free resonance | about 1.5 Hz on the flexures, almost undamped |
| First bending mode of the lever | about 90 Hz |
| Flexure stiffness at the pan | about 5 N/m |

The counterweight keeps coil heating down to about 50 mW, but it means the current must pass smoothly through zero with no dead spot or step. For catching a dropped sample the driver should be able to give 45 mA either way, briefly, into a coil that may be warm. We tried a PWM motor driver first. The lever sang and the reading was hopeless, so the coil current must be continuous.

One digit is roughly 0.22 µA of coil current. That is 5 parts per million of full swing. Whatever senses the current will also warm as the current moves away from zero, and a 10 ppm shift in it at either end of the range is a whole digit.

## Position sensing

A blackened metal vane, 0.3 mm thick, hangs from the lever and passes through a slot in the board. It moves up and down by at most 0.5 mm. The light source and detectors belong on this board, looking across the slot. The workshop will cut the vane to suit you, with a plain edge or a small window at whatever height above the board you need. Tell us the slot size too; about 4 x 15 mm suits the vane.

With the flexure stiffness above, 0.2 µm of shift in the null position is 0.1 mg. So the null must not move when the LED dims with temperature or age, when somebody switches on the room lights (100 Hz flicker included), or when the coil driver a few centimetres away gets warm.

The control loop may be analogue or digital. It needs roughly 10 to 15 Hz of bandwidth and must leave the 90 Hz mode alone.

## The magnet

It is ordinary neodymium and loses about 0.1 % of its strength per degree. Between empty and full pan that is 20 mg per °C, and the empty reading alone moves by about 10 mg per °C. We will glue a thermistor to the magnet on 15 cm leads, and firmware will correct the reading, so the board must resolve changes of 1 to 2 millikelvin on it over a 15 to 30 °C room range.

## Everything else

- Supply is a 12 V DC wall adapter, 1 A, barrel jack. It's a cheap switcher with visible ripple, and pupils will plug in the wrong one, so reversed polarity and 24 V should do no harm.
- USB-C to a laptop for logging, data only. The balance must read the same whether or not it is connected, and laptops bring their own ground noise.
- A 4-pin I2C header for a small 3.3 V OLED outside the case, and connections for a remote tare button. Leaning on the case ruins a weighing.
- Two-pin connection for the coil, going to hair-thin leads that carry the current onto the lever.
- An indication, on the display or an LED, when the loop is out of range or the vane is on a stop.

The board lies flat in the base of the balance, under the lever, inside the draught shield. Warm air is therefore a force: half a degree of gradient in that chamber can push the pan by around 0.1 mg. Keep the total dissipation in there under 1 W, as steady as you can make it from empty to full load. Anything steel or magnetic near the vane slot or coil is unwelcome, since the magnet will pull on it.

The base has room for 120 x 80 mm, with the slot near the middle of one short edge and all cables leaving at the opposite end. Component height is limited to 12 mm. The microcontroller is your choice; firmware will be written by our computing club, so something with a free toolchain, please.
