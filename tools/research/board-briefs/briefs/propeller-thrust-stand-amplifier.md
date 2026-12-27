# Thrust stand board: thrust, torque, electrical power and RPM

Motor and propeller spec sheets disagree by 20 %, so before our students build a competition drone we want to measure. The electronics must be ready to test thirty combinations this term, with budget for one respin.

**What bolts onto it**

- Three load cells, 350 ohm full bridges, 2 mV/V, on half-metre shielded leads. One 5 kg cell takes thrust. Two 2 kg cells on a torque arm take torque.
- The motor supply: 3S to 6S LiPo, so 9 to 25.2 V, passing through the board on its way to the ESC. Up to 60 A for minutes, 100 A for ten seconds.
- RPM from either a tap on one motor phase wire or an optical pickup (3-wire, 5 V, open-collector output). Up to 30,000 RPM. Our motors have 12 to 28 magnet poles.
- A 10k thermistor on a 1 m lead, taped to the stator.
- The ESC throttle signal, driven by the board: ordinary 1 to 2 ms servo pulses and DShot300.
- A latching emergency-stop button, normally closed.
- USB-C to a laptop, full speed.

**What we need from the data**

Thrust, and the force on each torque cell, should be good to 1 g after averaging down to 10 Hz. Current should be within 1 % from 5 A up, and voltage within 0.5 %. Forces, current and voltage at 1000 samples per second or more, taken at the same instant (100 µs is close enough), because we want to see throttle steps too. A small three-blade prop puts out blade-pass vibration above 1 kHz. It must not fold down into the record as slow thrust wobble.

**Why we aren't using hobby load cell modules**

One gram on the 5 kg cell is about 2 µV with 5 V on the bridge. The same board carries 100 A, chopped by the ESC at 24 to 48 kHz, and a tenth of a milliohm of shared copper at 100 A is 10 mV. Our breadboard version read 40 g of "thrust" when we loaded the motor supply with a resistor and no propeller at all. The new one must show no visible shift.

The phase tap swings the full battery voltage at the ESC's switching rate, with the commutation we want to count buried in it. Long battery leads also spike well past 25 V when the ESC chops or brakes.

**Laptop and safety**

The laptop is often charging, so it must be galvanically isolated from the battery, the cells and the motor. We calibrate with hanging weights and no battery connected, so the measuring side has to run from the laptop's USB port alone, within 500 mA at 5 V.

If USB drops out, the software stops talking, or someone hits the stop button, the throttle signal goes to zero or stops within 100 ms; our ESCs cut the motor when it stops. The button has to work even when the microcontroller has crashed. Applying power must never twitch the motor.

**Practicalities**

We know STM32, so please use one, with a debug header. The board sits indoors in a printed tray, outside the prop wash. Bring the battery and ESC cables in at one end and the load cells in at the other. Nothing should pass 80 °C at 60 A in still air, since we touch things.

Converter, current sensing, isolation scheme and high-current connection are yours. Four layers is fine.
