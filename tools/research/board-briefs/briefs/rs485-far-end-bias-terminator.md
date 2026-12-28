# RS-485 end-of-line terminator with bias and idle-health lights

The classic mistake on a Modbus trunk is a bare resistor at the far end and nothing holding the pair when nobody talks. Receivers then see almost zero volts and invent characters. Next term my building-controls apprentices will wire such a trunk: up to 300 m of 24 AWG twisted pair, about twenty modern low-load devices, 9600 to 115200 baud. I want a small board to sit at one end of the trunk, do the job properly and show the class what the line is doing.

It provides the 120 ohm termination and the only bias on the trunk. The other end has a plain 120 ohm resistor. With both fitted, I need at least 200 mV idle across that remote resistor, after a cable whose two conductors add roughly 50 ohms in series. Don't simply bias harder: a standard driver only promises 1.5 V into 54 ohms, and termination plus bias must not load it more heavily than that.

Four lights, readable from two metres:

- supply present
- idle level good
- idle level too high, which means the far resistor is missing
- traffic

Neither idle light on means the pair is shorted, over-terminated or fighting someone else's bias. Good and too high are only a couple of hundred millivolts apart, on a pair that may sit anywhere from -7 to +12 V against our common. The idle lights must not flicker or change their verdict while data is passing. I considered a swapped-wires light and dropped it, since the board's own bias would hide the fault.

Power is whatever the panel has, 9 to 30 V DC, sometimes connected backwards, under 40 mA. With power off, the termination must stay and the traffic must still pass. Terminals are A, B, common and shield on one side, supply on the other.

Students will touch the terminals after crossing a carpet, and one will land 24 V DC across A and B for a minute. It should survive both.

No microcontroller, please: I want to put the schematic on the projector and explain every part. Tell me whether you think the supply needs isolating from the bus, and why.
