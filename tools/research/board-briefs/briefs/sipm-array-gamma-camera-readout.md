# Readout board for a handheld gamma camera with an 8 x 8 SiPM array

An old handheld gamma camera used to show visitors to our science club where the radioactivity in a room actually is: the uranium-glazed plate on the shelf, the thoriated lantern mantle in the drawer. It died, and the replacements are priced for nuclear power stations. Plenty of cheap boards will give you a spectrum from one sensor. None of them give you a picture. I'm rebuilding the insides and need the electronics.

The detector is settled. Light comes from an 8 x 8 block of GAGG crystals, one crystal per sensor pixel, behind a tungsten pinhole. Under the crystals is an onsemi ARRAYJ-60035-64P-PCB, which is 64 silicon photomultipliers of 6 mm each on a 50.4 mm square board. It plugs in through two 80-way Samtec QTE connectors on its back, so your board needs the matching QSE pair in exactly the right relative position. No cable. All 64 cathodes are common. Each pixel has a standard output and a fast output, and I have no use for the fast ones.

I don't want 64 channels of electronics. The usual trick is to share each pixel's charge among a few outputs so that their ratios give position and their sum gives energy. I have four channels in mind. How you do the sharing, whether with resistors, capacitors, row and column buffers or some mix, is the main thing I'm asking you to work out.

What it should achieve:

- Energy range 30 to 1500 keV. At 2.5 V over breakdown I estimate roughly 0.1 nC per flash at the bottom and 5 nC at the top, delivered in a few hundred nanoseconds.
- In a flood image, all 64 crystals show as separate spots at 60 keV and above, including the corners. At 30 keV I only need to know that something hit.
- Energy resolution limited by the crystal, not the board. I hope for 10 % or better at 662 keV after per-pixel correction in software.
- 5000 flashes per second with less than 10 % lost.

Now the parts that worry me. Each pixel is about 4 nF, so the array as a whole is around 0.27 µF. Hang that on a passive network and the pulse shape starts to depend on which pixel fired, and a shaper that sees different shapes reports different energies. The four channels also have to agree with each other in gain and timing, and keep agreeing as the case warms in someone's hands, or the picture bends.

Then there is dark noise. At room temperature the whole array fires on its own something like a hundred million times a second. Any scheme that sums all the pixels collects that too. It roughly doubles for every 10 °C. The baseline will move with it, and the trigger has to cope.

The bias is one rail for all 64. Breakdown is 24.2 to 24.7 V and I expect to run 2 to 3.5 V above it, adjustable from firmware. Breakdown climbs 21.5 mV per degree, which at 2.5 V over is nearly 1 % of gain per degree, so the bias should follow a temperature measured at the array, not next to the battery charger. At that setting dark current is around 60 µA cool and could reach 300 µA at 40 °C. Allow 1 mA, limit it, and make sure a big flash in one pixel doesn't dip the rail for the next event. Ripple from the boost converter goes straight into the signal through all that capacitance.

Power is a single 18650 cell, about 3.4 Ah, in the grip on a short lead, charged over USB-C from any ordinary 5 V charger. I want six hours of use, which works out at about 1.5 W average for everything. It has to be usable while charging, even if images are slightly worse.

The processor is your choice. It needs to take four simultaneous samples or integrals per event, compute position and energy, and build a 64-pixel map with a spectrum for each pixel. The picture is shown on a phone or tablet, so I need Bluetooth LE or Wi-Fi, and I want the same data over USB, including a mode that streams raw event values for calibration. On the board itself, a power button, two status LEDs and a small sounder for clicks are enough. An on-board test pulse into the four channels would save a lot of puzzling.

The case is a printed pistol-grip housing. The board sits directly behind the detector and can be up to 60 mm wide and 110 mm long, with the detector at one end and USB at the other. The detector end must be light-tight, so no LEDs near it, and nothing tall can sit under the array where the two boards mate. Indoor use, 5 to 40 °C.

Four layers is fine, and six if the connectors force it. I'll fit the array, crystals and tungsten myself. This is for demonstrations and not for safety decisions.
