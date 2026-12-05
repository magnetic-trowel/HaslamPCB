# The Southerly - Split Keeb

Board `pcbcorpus-wibblyghost-southerly-split-keeb-southerly-ca3258` from https://github.com/WibblyGhost/southerly-split-keeb at `c8bf7f883a94`, file `kicad_output_rh/southerly.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/WibblyGhost/southerly-split-keeb/c8bf7f883a94113783672b88b8adae0414605e5b/README.md.

## Description (upstream)

Brrrr is it cold down here in New Zealand winters!

Intro:
In 2024 I was getting some serious wrist pain issues from typing all day at my job as a programmer, so I ventured into the world of split keyboards.

Initially I was just curious, but as time went on I really enjoyed the idea of having two keyboard halves an was quite keen on the staggered column. This quickly turned into a purchase of my first split keyboard, the ZSA Voyager. I quickly fell in love with the keyboard and how it felt with my hands.
Alongside also purchasing a Logitech MX Ergo trackball mouse.

I had quite a tough learning experience to switching to the Voyager strictly due to the fact that whilst I changed keyboard layouts, I switched from traditional mice to trackball mice, and started learning the ColemakDH keyboard layout.

Switching to the new layer system, getting rid of the numpad, F-keys, moving spaces, tabs and enters; whilst incredibly fun, was quite intensive switch over. But now sitting here a few months after my mission to improve desk ergonomics; I'm feeling a hell of a lot better with all my pain, voila, gone!

Layout Printouts/Design - ErgoGen:
I came across ErgoGen when researching about split keyboards, this piece of software is marvelous... complex but marvelous. It took me quite a while to figure out how to use ErgoGen and their official docs are still a WIP meaning I was initially going blind with this software.

I came across this youtube video ErgoGen Tutorial which dramatically helped me start with the design of my keyboard.

Another great guide I came across was this one, which in my honest opinion, is the best ErgoGen doc set I have found to date; ErgoGen Full Guide

As an initial design process I decided to create a few models, drill holes and tried them out on my fingers. With my owned Voyager, I was able to replicate quite easily the positioning I wanted all the keys in, with the addition of a couple more thumb keys.

There was going to be three layers to the case design which I'll get into later. But the brief is a bottom plate which becomes the surrounding case, a top plate which sits just under the switches (they click into the top layer) and the circuit board which will be centered below the top layer by a few millimeters.

PCB Design - KiCad:
Once I sorted out the prototyping of the board I moved on to the wiring of the circuit board. The PCB was designed with the idea of being reversible, meaning you can mount the components either way, but there was a caveat there.

The PCB design was fairly straightforward running the horizontal traces on one layer and vertical traces on the other, with an addition of two ground planes and thicker VCC/GND traces. The only annoying thing was that KiCad, for the life of me, doesn't support angle snapping at strange angles; and my thumb cluster is on a 30° angle. Making the thumb cluster super messy. Sigh...

The RGB data in and data out connectors were not a part of the schematic so I had to use a third party plugin to help me modify the web and attach the string of LED's to one of the PCB's pinouts. WireIt

After designing the PCB I shipped the Gerber off to JLCPBC to print off for me.

Case Design - AutoDesk Fusion:
Whilst ErgoGen can and does generate most 3D print designs and DXF files, I found it quite fiddly changing the YAML constantly to design a case.

So instead I decided that the best course was to get a rough outline in ErgoGen, then work the rest of the design in AutoDesk. The ErgoGen created some annoying fillets in the output, so I removed those and re-created the fillets to clean up the design.

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 151.85 × 149.12 mm; 87 footprints, 78 nets.
- Corpus tags: 2layer, addressable-leds, audio, keyboard.
- Parts: switches: 28× switch_choc_v1_v2 [switch_choc_v1_v2]; also 56 diodes.
