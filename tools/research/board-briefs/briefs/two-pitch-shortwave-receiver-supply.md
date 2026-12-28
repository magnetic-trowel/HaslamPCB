# 5 V supply that steps out of the way of your radio

Every switching converter whistles at multiples of its own clock, and sooner or later one lands on the shortwave station you want. We're building a small aluminium box for listening from a car or cabin: a USB receiver, its hub, and a supply making 5 V from a 12 V battery. The supply gets a front-panel switch with two pitches. Hear a whistle, flip it, and it's gone.

So the two sets of harmonics must never meet. Anywhere from 1.8 to 30 MHz, a station sitting on a harmonic at one setting should be at least 20 kHz clear at the other. 1.0 and 1.1 MHz collide at 11 and 22 MHz. You choose the pair. No spread spectrum: it turns one whistle into hiss everywhere.

- Input 10.5 to 15 V on a two-pin plug that someone will wire backwards. In a car, expect the usual spikes.
- Output 5 V within 4 %, 0.2 to 1.5 A, on a USB-A socket, power only. The clock must stay put across that range.
- Flipping the switch must not restart the receiver.

The antenna socket is on the same panel, 2 cm away, and the battery lead runs beside the coax. No harmonic should measure over 10 µV into 50 ohms there.

The box is closed and reaches 50 °C inside. Two layers, please.
