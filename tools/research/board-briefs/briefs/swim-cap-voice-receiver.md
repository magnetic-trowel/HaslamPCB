# Voice receiver for a swimmer's cap, magnetic link, all analog

Bluetooth dies within a few centimetres of water, but a low-frequency magnetic field gets through. So I've laid a wire loop around one lane of the pool where I coach, and it transmits my voice as FM. Now I need the part the swimmer wears: a small potted board that picks up the field, recovers the speech and drives a bone-conduction transducer behind the ear.

**The signal.** The carrier is 125 kHz with 5 kHz peak deviation, and the audio is 300 Hz to 3 kHz. That needs about 16 kHz, so a very sharp pickup resonance distorts speech. I estimate the field at the swimmer's head is around 30 nT rms in mid-lane, 100 nT close to the wire, and as little as 5 nT near the bottom after a dive. I want clear speech over that whole range with no change in loudness.

**The hard part is direction.** At any spot in the lane the field points one way, while the swimmer rolls, breathes to the side and flips at the wall. A single coil goes silent whenever it lies across the field. I expect three pickups at right angles, but simply adding their outputs doesn't cure it: there is still an orientation where the three cancel. I want no dropout in any orientation and no click or thump during a roll, which takes about a second.

The pickups give microvolts to a few millivolts, and they sit within a couple of centimetres of an amplifier putting hundreds of milliamps into the transducer. If that amplifier, or any switching converter, radiates near the carrier, the receiver will hear itself. The transducer also has a magnet that can shift the tuning of a ferrite, so it hangs on a 100 mm lead.

**Output.** The transducer is 8 ohm. Give it about 50 mW average on speech, 500 mW peak, and no more, even in a fault: it is pressed against someone's head. With no carrier it must fall silent within a quarter of a second. Volume is set once before potting, with a trimmer.

**Power.** One small lithium-ion cell, 250 mAh, beside the board and with its own protection. I need eight hours with me talking a quarter of the time, and a cell on the shelf for two months should still be usable. Charging is through two gold contacts at the surface of the potting, 5 V from a cradle, overnight is fine. Those contacts spend their life in chlorinated water, so they must carry no voltage when the unit isn't in the cradle. There is no button. Suggest an on/off method that survives potting.

**Size and conditions.** The board can be up to 50 x 30 mm, with a total height of 7 mm including the pickups. Water runs from 10 to 32 °C and a hot poolside reaches 50 °C. Resin squeezes parts as it cures and adds stray capacitance, so bench tuning will shift. Either tolerate that or leave me a way to trim it afterwards.

**No microcontroller, please.** I don't want firmware to maintain or a digital clock running next to the pickups. Ordinary logic parts are fine.

Pickup type, the way the three axes are combined, the demodulator, the amplifier and the charger are up to you. I'd like test pads for each axis and the audio. The loop transmitter and its licensing limits are my job.
