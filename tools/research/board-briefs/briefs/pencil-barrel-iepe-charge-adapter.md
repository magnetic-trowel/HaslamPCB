# In-line charge-to-IEPE adapter for vibration work

My old charge-output accelerometers refuse to die, but my analyser only has IEPE inputs. The little barrel adapter that joined them did die, and it's discontinued, so I'd like to build a batch.

The sensor plugs into a 10-32 coaxial jack at one end; with its cable it is at most 1 nF. A BNC jack at the other end feeds up to 50 m of ordinary coax. There is no battery: the analyser sends a constant current, normally 4 mA but anywhere from 2 to 10, from a 24 V source, and the signal rides on the same wire.

I need:

- 1 mV/pC within 2 %, whatever the sensor cable
- 1 Hz to 10 kHz at the -3 dB points
- ±5 V peak output at 4 mA, sitting on a resting voltage of 9 to 12 V
- under 20 µV rms noise in that band with a 1 nF source

The barrel is a metal tube and also the signal return. Board at most 9 x 45 mm, 7 mm high with parts.

The low end is the hard bit: down at 1 Hz, a fingerprint near the input makes the reading wander, and I work in damp pump rooms, 0 to 60 °C. Sensors get dropped while plugged in and people touch the centre pin; it should survive both and settle within seconds.
