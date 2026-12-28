# Battery-powered floating injector for power supply loop measurements

My scope will draw a Bode plot of a DC-DC converter's loop if I can put its generator signal in series with the feedback path. The usual way is a transformer across a small resistor. Mine is hopeless below a few hundred hertz and saturates if a few milliamps of DC find their way through it. I want to replace it with an amplifier in a little box that floats on its own batteries.

**How it is used.** I break the converter's feedback at the top of the divider and bridge the gap with a 10 ohm resistor. That resistor should live on this board, across the two output terminals, so the converter's loop stays closed whether the box is on, off or flat. One terminal goes to the converter output, the other to the divider. My scope probes clip to those same two points and the scope compares them. The generator comes in on a BNC whose shell is at scope earth, and the converter under test is earthed there too.

**What I need from it**

| | |
|---|---|
| Generator input | BNC, up to 5 Vpp, seen as roughly 50 ohms |
| Injected signal | 0.5 Vpp across the 10 ohms at full input; mostly I use 20 to 200 mVpp |
| Range | 10 Hz to 30 MHz within 3 dB, no peak above 2 dB with 15 cm twisted leads |
| Converter output voltage | anything from 0.6 to 60 V DC, either polarity |
| DC shift added to the converter | under 5 mV |

Absolute flatness is not precious, since the scope takes a ratio. A resonance is a different matter, because it changes how hard I'm pushing the loop halfway through a sweep.

**The part I got wrong last time.** I built one with a wideband buffer, two 9 V batteries and a capacitor from the generator to the buffer input. On paper it floated. But the generator is referenced to earth while the buffer's common was sitting on the converter's output, so the buffer's real input was the generator *minus* whatever AC was on that output. It fed the converter's own ripple back with the opposite sign and effectively opened the loop. At low frequency, where the loop gain is 60 dB, the supply wandered off and hunted. So the input has to respond to the generator's centre-to-shell voltage and ignore movement between earth and the floating side. I'd like 40 dB of rejection from 10 Hz to 100 kHz and still 20 dB at 10 MHz, on real, mismatched components. By 40 dB I mean that 1 V of movement between the two sides puts no more than 10 mV across the 10 ohms.

The second lesson is stray capacitance. Everything on the output side, including two batteries and their wiring, moves with the circuit under test. Whatever capacitance it has to the BNC shell hangs on my converter's feedback path, and with lead inductance it makes a resonance in the tens of megahertz. I'd like under 30 pF in total between the floating side and earth, not counting any deliberate coupling in the signal path. If you do couple through capacitors, tell me what they present to the converter.

**Do not blow up my load.** The rail being measured may be a 3.3 V one feeding my only prototype, and whatever appears across the 10 ohms is added to it. If one battery drops out, or the thing is switched on or off mid-measurement, the voltage across the 10 ohms must never exceed about 0.5 V in either direction. (Processor core rails I'll measure into a dummy load.) Also, I will certainly clip the leads onto a live 48 V output. That step arrives at the input coupling, and it must not reach my scope's generator or the amplifier inputs with any force.

**Power.** Two ordinary 9 V alkaline blocks on snap leads, in a compartment beside the board. It should keep working down to 6 V each and last at least ten hours. No charger, no USB: any wire to the outside defeats the point. I want an on/off switch that disconnects both batteries, and an indication when *either* one is low. An LED that eats as much as the amplifier would be silly.

**Physical.** Plastic hand-held box, so no help from a shield. BNC at one end, two 4 mm binding posts at the other, on 19 mm centres. The board gets 70 x 45 mm. Bench use, room temperature. Two layers would suit me.

Amplifier choice and how you reject the earth-side signal are up to you: a differential receiver, a magnetic or optical path, or some mix. If you split the band between two paths, the join must not show up as a notch. This is for low-voltage outputs only; mains primary-side loops are out of scope and the label will say so.
