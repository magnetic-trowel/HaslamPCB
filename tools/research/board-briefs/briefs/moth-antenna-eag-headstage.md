# Headstage amplifier for moth antenna recordings

We test pheromone lures by mounting a cut moth antenna between two chlorided silver wires, blowing an odour puff over it and recording the dip in voltage.

**The signal**

Responses run from 0.1 to 5 mV and last 0.2 to 2 s. The antenna looks like 1 to 20 megohms, rising as it dries, and the electrodes add up to 100 mV of slowly drifting offset. I need DC to 100 Hz, with noise below 10 µV RMS referred to the input from a 10 megohm source. AC coupling bends the slow responses.

**Connections**

- Two electrode leads and a ground lead to the antenna's base, about 10 cm long.
- BNC to our recorder, ±2.5 V full scale, with a gain switch for x100 and x500.
- A knob to null the electrode offset, and a push button that gives the valve controller a 0.5 s contact closure (24 V, 20 mA). That box shares its supply with the solenoid, so its ground must not reach the antenna.

**Living conditions**

It sits on a micromanipulator, so palm-sized, and runs a 40-hour week from one 9 V battery. No processor.

Mains wiring, an air pump and the valve are within 30 cm, and the air is humidified. Our last amplifier drifted on damp days and stayed pinned for a minute after anyone touched an electrode. This one should recover within a second.
