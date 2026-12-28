# Two-wire charge converter for 600 °C accelerometers

We measure vibration on turbine casings and exhaust parts with bare piezoelectric accelerometers. They survive 600 °C because there are no electronics in them. This board sits at the cool end of the sensor cable and must look like an ordinary constant-current (IEPE) accelerometer to any analyser. The differential converters we can buy need at least 8 mA; most of our analysers supply only 4 mA.

**Sensor side**
- Differential, 10 pC/g, 1 nF, both wires floating from the case
- 10 m of mineral-insulated cable, adding about 3 nF, with its sheath on the engine
- Insulation falls from gigohms cold to 100 kΩ when hot, between the wires and from each wire to the sheath, and not evenly. Gain and low-frequency response must not follow it.
- Shaking the cable generates charge on both wires; reject what is common to them by at least 40 dB
- Heating can charge an unplugged sensor to hundreds of volts. Connecting it then must do no damage.

**Output side**
- One coax, up to 30 m, carrying both signal and supply
- Constant current from 4 to 10 mA, source compliance 24 to 30 V
- Bias between 10 and 13 V, hot or cold
- 1 mV/pC within 2 %, ±5 V peak (500 g)

**Performance**
- Flat within 5 % from 10 Hz to 5 kHz
- Noise under 150 µV rms, 5 Hz to 10 kHz, with 100 kΩ and 4 nF across the input. The hot insulation makes noise of its own, about a third of that.
- Back to normal within two seconds of an overload

**Mechanical**
- Slides into a stainless tube: 20 mm wide, 65 mm long, 6 mm total height.
- A short pigtail to the sensor cable's plug solders on at one short end, the coax at the other
- -20 to 85 °C beside a running engine, so heavy parts are a liability

The tube may touch the engine while the analyser is earthed 30 m away. Please decide how sheath, tube and signal return relate, and tell us. No microcontroller, sensor ID chip or adjustment pots; amplifier arrangement and parts are open.
