# New 128 MB PC133 SO-DIMM for old laptops and panel PCs

Two memory sticks died this year in machines I can't replace because of the software on them: a handful of early-2000s laptops and two industrial panel computers. They all take 144-pin SDRAM SO-DIMMs, and all I can buy is used or refurbished. Help me make a new one?

I'm after a plain unbuffered, non-ECC, 3.3 V module: 128 MB, PC133 at CAS latency 3. How you make up the 128 MB is your decision. My machines have run used modules with four big chips and with eight smaller ones, though I know some older chipsets can't address the big ones, so print the organisation on the board. I only ask that the memory is still in production and in a package I can rework by hand.

The BIOS reads a little configuration memory on the module at boot. I need some way to write it after assembly, and a laptop mustn't be able to overwrite it by accident.

There's no slack in the mechanics. It has to be the standard 144-pin outline and contact pattern, 1.0 mm thick at the contacts, no taller than 31.75 mm and no more than 3.8 mm through the chips, or it won't go under the laptop covers. The panel PCs get opened every year, so choose a contact finish that survives that if the board house offers one at this thickness, and tell me what I'm giving up if not.

What worries me is timing. I can't change the motherboards or see their layouts, and each was tuned around ordinary modules of the period. To every one of them, mine has to look like one of those, in delay, in loading and in how clean the edges are. A card that's tidy on its own terms but unlike the originals could fail in one machine and pass in the next.

The socket's 3.3 V is all the power there is, about 0.6 A in sharp bursts.

Success is each machine passing a weekend memory test, lid shut. Everything else is up to you.
