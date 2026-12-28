# Analog infrasound front end for a volcano-watching logger

Our volunteer group owns good 24-bit loggers but lacks a quiet voltage to feed them. Please design the sensor board for one infrasound channel, 0.05 to 20 Hz, sitting in a vented box beside the logger: no processor, no digital output.

Sensing is by a passive silicon differential bridge, around ±250 Pa, with two tube barbs. One port goes to the outside air; the other reaches it through a slow capillary leak and a small flask that I supply, which sets the 0.05 Hz corner. Suggest a bridge I can buy; I'll solder it. People have snapped sensors off their boards that way.

Full scale is ±25 Pa for ±5 V between the wires, balanced, down 20 m of shielded pair. I'd like noise below 5 mPa rms. The logger samples at 50 Hz, so keep the response within 1 dB to 20 Hz and at least 50 dB down by 30 Hz. The bridge's own offset can be worth tens of pascals and it wanders; it must not eat the range.

Supply is a 12 V lead-acid battery, 10.5 to 15 V, shared with the logger. Stay under 15 mA.

The enemy is warmth, not hum. Trapped air that warms by three millionths of a degree reads like a millipascal, so a warm regulator or a draught across the sensor looks exactly like a distant eruption.
