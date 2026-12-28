# 90 V and 1.5 V battery replacement for valve portables

Our vintage radio club has about a dozen 1950s portable sets that work perfectly and can't be played, because nobody makes the 90 V battery any more. I'd like a board that goes into a replica battery carton with rechargeable cells and behaves like the original: you plug the set's battery leads in, you turn the radio on with its own knob, it plays. No change to the radio.

**What the radio wants**

| Supply | Voltage | Typical load | Notes |
|---|---|---|---|
| Anodes (HT) | 90 V, within 5 V | 10 mA, up to 15 mA on loud passages | the set has its own reservoir capacitor of some tens of µF |
| Filaments (LT) | 1.40 to 1.50 V | 125 mA (ours all have the low-current valves) | must never pass 1.6 V, even for an instant at switch-on |

The valves are directly heated and irreplaceable, and one overshoot takes out all four.

The two negatives are not the same point. Many of these sets get their grid bias by running the whole anode current through a resistor of about 470 ohms between HT negative and the filament side, which gives roughly 4.7 V. If the two negatives meet anywhere on our board or through the cells, that bias is shorted out and the output valve suffers. Both supplies leave on one four-way connector.

**The hard bit**

The carton sits a few centimetres from the ferrite rod or frame aerial of a sensitive receiver covering 150 kHz to 1.6 MHz, with an intermediate frequency around 455 kHz. Ordinary boost modules whistle all over the dial, and even very slow inverters rattle loudly if their switching edges are sharp. So radio silence decides the design: with the set tuned to a weak station or between stations, on long or medium wave, I should not hear that the pack is there. Hum counts too, so keep ripple on the 90 V to a few tens of millivolts. I will give up efficiency for this, and a transformer that has to be bought or wound separately is acceptable.

**Power and switching**

The cells are five NiMH C cells in series, 4500 mAh, so 5 to 7.2 V. I want at least 12 hours of listening per charge. I take them out to charge them, so no charger on the board, but it must survive cells put in backwards and stop before it flattens them.

The pack has to notice the radio's switch closing, which connects both the HT and LT circuits at once, and have the set playing within about three seconds. When the switch opens it should go back to sleep by itself in a second or two. A radio may sit on a shelf for months, so asleep it may draw 20 µA at most.

People will handle these leads. With the radio off, the terminals should fall to a few volts within five seconds. Some sets have leaky old capacitors, so a shorted 90 V output must limit itself to around 25 mA and do no damage.

**Size and freedom**

The board gets 100 x 70 mm of the carton with 35 mm of height, beside the cells. It is closed cardboard, so it mustn't get noticeably warm. Two layers, please.

Converter type, operating frequency, any shielding, and whether there is a small microcontroller are all up to you.
