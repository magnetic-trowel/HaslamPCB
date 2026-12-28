# SFP+ module on SMAs, with USB readout

Half the surplus optical modules we buy for sending odd signals over fibre arrive with no history. Our student team needs a bench board that takes one SFP+ module and gives us its transmit and receive pairs on four SMA connectors, plus a USB port to talk to it. We start next month, so please use parts that are in stock.

The coax side has to be good for 10.3 Gbit/s. From SMA to the cage connector, aim for less than 1.5 dB loss at 5.2 GHz, return loss better than 15 dB up to there, and the two halves of each pair matched within 3 ps. The board is our reference, so its flaws will look like the module's. Add a through line with its own two SMAs that lets us measure the board's loss and subtract it. All the SMAs need room for a torque wrench, which forces the pairs to split apart on their way out.

Over USB-C we want to:

- read and write the module's memory and diagnostics (temperature, optical power, laser bias)
- see module present, loss of signal and transmit fault
- switch the transmitter, which must be off at power-up and whenever the USB side is dead
- read the current into the transmit and receive supply pins separately, to about 2 mA

Memory writes also need a physical switch. We have already ruined a module with a bad script.

Power is the same USB port, a laptop, so count on 5 V at 500 mA and no more. Modules draw up to 1.5 W at 3.3 V, and each supply pin must stay between 3.14 and 3.46 V at the connector, after whatever you use to measure current. We will swap modules live. A module can pull 400 mA on each pin going in, which must not reset the USB link or upset the laptop. Supply noise shows up as jitter, so we'd like under 10 mV RMS at the module from 10 Hz to 10 MHz.

Budget: four layers on ordinary board material. No case, just rubber feet. The microcontroller is your choice if it has open tools. We don't need a pattern generator, clock recovery or QSFP.
