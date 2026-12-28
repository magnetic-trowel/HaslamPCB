# Six-beam 2.4 GHz gateway for warehouse shelf sensors

We are measuring how much a steerable antenna improves packet delivery from battery sensors in a working warehouse. About 200 shelf tags report temperature over 802.15.4, and our present gateway, with an ordinary whip, loses packets whenever the Wi-Fi access point 15 m away is busy. We need a gateway that can listen towards one group of shelves while turning its back on that access point, and choose again for the next packet. No motor, no phase shifters.

The principle we want is the switched parasitic array: one driven quarter-wave monopole surrounded by six passive ones, all standing on a round board that is also their ground plane. A diode at the foot of each passive element either connects it to ground, where it reflects, or leaves it open. Selecting the right combination gives a beam every 60 degrees, and leaving all six open gives a roughly all-round pattern. How the uprights are made and fixed is up to you, provided a technician can fit them repeatably; a millimetre of height matters.

What we would call success, over 2400 to 2483.5 MHz:

- each beam at least 3 dB stronger in its direction than the all-round mode
- at least 10 dB front-to-back, and the six beams alike to within about 1.5 dB
- return loss at the radio of 10 dB or better in all seven modes
- a new pattern fully settled within 20 microseconds of the command

The tags transmit in assigned slots, so the gateway always knows who is next. Pattern changes happen in the gap between packets and must be timed by the radio's own events, not by the host. Diodes that switch on briskly can still be slow to let go, and an "open" diode is really a fraction of a picofarad in series with the element, which detunes it. The published antennas of this type mostly come from simulation with idealised switches, so please carry the real diode's on-resistance and off-capacitance through the design.

Our firmware is on the nRF52840 and we want to keep it, used as a bare chip or a module without its own antenna. Its +8 dBm output is enough; no amplifier. We also need a way to disconnect the radio and attach a 50 ohm analyser to the driven element, because we will measure every board. Debug access and one status LED complete the list.

A USB-C cable up to 3 m long carries 5 V and full-speed data to a small Linux computer. Draw should stay under 150 mA, including whatever holds the diodes in their chosen state.

The unit hangs upside down from the ceiling under a plastic dome, uprights pointing to the floor, 0 to 40 °C. The board may be up to 130 mm across, with 45 mm clear on the element side and 12 mm on the other. Three screws hold it.

The wiring is what worries us. Bias lines run into the middle of the antenna, and any conductor there that carries 2.4 GHz current becomes an eighth element nobody designed. The USB cable can do the same on a larger scale, changing the pattern each time somebody moves it. We would rather find a hole in the all-round pattern on your side of the drawing than in our chamber.
