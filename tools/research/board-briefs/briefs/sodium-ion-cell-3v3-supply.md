# 3.3 V from one sodium-ion cell, right down to empty

My water-trough monitors sit out all winter. I'm moving them from lithium to a single 18650 sodium-ion cell because the ones I'm buying are rated to discharge at -40 °C. The snag is voltage. Full is 4.0 V, nominal is 3.0 V, and there is still useful charge left at 1.5 V. Regulators meant for lithium quit long before that. I need a small module between the cell and the radio node that uses all of it.

**What it must do**

- Input: 1.5 to 4.0 V at the board, from a 1.2 Ah cell in a holder on 100 mm leads.
- Output: 3.3 V within 3 %, up to 600 mA.
- Load: the radio transmits for 2 seconds once an hour at 600 mA, then the node sleeps at a few microamps. I'm after three months on a charge.
- Own consumption while the node sleeps: under 20 µA, with 3.3 V still present.
- Temperature: -30 to 50 °C, some condensation.

**What worries me**

- The cell passes straight through 3.3 V on its way down. The last module I tried hunted there, and the radio lost packets. I want less than 50 mV of ripple through that region.
- Near empty, 600 mA out becomes roughly 1.5 A in, just when the cell is weakest.
- Somebody will put the cell in backwards, in the dark, with gloves on. That must do no harm, and a plain series diode would waste what I'm trying to gain.

**Cutoff**

I'd like to choose the voltage where it gives up, somewhere between 1.5 and 2.5 V. Once unloaded, the cell recovers a bit, and the module must not restart, collapse and repeat all night. It should stay off, drawing next to nothing, until a charged cell goes in, then start without a button.

Charging happens elsewhere. Keep the module to about 30 x 20 mm with solder pads or a small header along one edge. Two layers please. The rest is up to you.
