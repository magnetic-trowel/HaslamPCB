# Weight transmitter for an additive hopper

I make soap in batches, and one liquid additive drains from a small hopper hung on a single load cell. I need a board that turns that cell into a weight my PLC can read, so the PLC can tell how much is left and how fast it is going down. There is no operator and no display.

The cell is a 10 kg single-point type, 350 ohm, 2 mV/V. The hopper weighs 2 kg empty and holds up to 6 kg. With 5 V on the bridge, one gram is one microvolt.

What I need from the board:

- With the hopper hanging still, readings steady to 1 g peak to peak.
- Five fresh readings a second.
- The board's own zero may move by no more than 1 g when the room changes by 5 °C. The cell creeps by a gram or two on its own; I deal with that in the PLC.
- After one calibration with weights, the board's span good to 0.05 % from 5 to 35 °C, cable included.
- A broken or shorted cell wire must be reported as a fault, never as a plausible weight.

The cell comes in on its own 50 m screened cable, six wires and the screen: excitation, sense and signal pairs, 0.25 mm² each, so about 3.5 ohm per conductor. The weight goes out as Modbus RTU on RS-485 at 19,200 baud, over 30 m to the PLC, which polls it. Calibration and address are set over the same link and must survive a power cut.

Power is the machine's 24 V DC supply, anywhere from 18 to 30 V, and it should survive being wired backwards. The dosing pump runs from the same supply. On the amplifier I have now, the weight jumps by several grams whenever the pump starts, and by a bit less each time the RS-485 transmits. That is the main reason I want a new one.

The cables land on 3.5 mm pitch pluggable screw terminals, the cell at one short end of the board and everything else at the other. The board goes in a plastic wall box that takes up to 100 x 60 mm with 20 mm of height above the board. The room gets damp and is hosed down now and then, though the box stays shut.

I'd like a zero button, a status LED and a programming header. Two layers if that doesn't cost me the reading. Converter, microcontroller and supplies are your choice.
