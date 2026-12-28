# Three-phase mains recorder that agrees with its twin in another city

Two of our grid monitors plugged into the same socket read almost a degree apart, and the gap changes between a cold morning and a hot afternoon. A degree at 60 Hz is 46 µs. That is useless for comparing two cities, and we have a dozen sites.

I want a board that measures the voltage phasor on one to three phases, stamps it against GPS time and sends it over Ethernet. Any two units on the same outlet should agree to 1 µs, over 0 to 50 °C, without matching them by hand. A known, fixed delay is fine; one that drifts with the weather is not. Magnitude to 0.2 % is plenty.

**Mains side.** Three phases and neutral through fused leads into shrouded terminals, 100 to 277 V phase to neutral, 50 or 60 Hz, at distribution panels, so treat it as CAT III 300 V. The neutral may be tens of volts from earth, or be swapped with a live by whoever wired the socket.

**Antenna.** SMA for an active GNSS antenna, 3.3 V, up to 20 m of 50 ohm coax going to a roof. The cable adds about 100 ns, so let me enter its length.

**Network and power.** One 100 Mbit RJ45 with standard PoE, under 6 W. I don't want it powered from the voltage it measures, because the outage is the part I need to record; the switch is on a UPS.

I touch the antenna plug, network plug and card while the panel is live, so all three need reinforced isolation from the mains inputs. The catch is that whatever crosses that barrier, and every filter in front of the converter, adds delay of its own.

It reports one phasor per cycle per phase, plus frequency, and keeps the last day on a microSD card when the network is down. If GPS drops out, timing should stay within 25 µs for five minutes, and the data must say it is coasting.

It goes in a DIN rail box, mains terminals on one side, everything I touch on the other. Converter, clock scheme and processor are your call.
