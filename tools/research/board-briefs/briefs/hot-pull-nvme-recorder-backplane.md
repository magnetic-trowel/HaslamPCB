# Four-drive NVMe backplane for a microscope that cannot stop recording

Our light-sheet microscope writes image stacks continuously for up to three days. Data goes to four 2.5-inch U.2 NVMe drives, and we want to pull a full drive, walk it to the analysis machine and insert an empty one while the other three keep writing. With our present cage, inserting a drive sometimes makes a neighbour vanish, and that ends the experiment.

The board stands across the back of a cage filling two 5.25-inch bays, with four 15 mm thick drives plugging straight into it. It can be at most 140 x 80 mm. We will print guides to suit your connector spacing. A separately powered 80 mm fan behind draws air through the board; with 100 W of drives in front, roughly a third of it has to be open.

On the rear, each drive gets its own x4 cable, 0.5 m long, SlimSAS 4i (SFF-8654) with SFF-9402 sidebands. These go to a PCIe switch card whose ports support surprise removal. Links must run at Gen4, 16 GT/s, 85 ohm differential. Reference clock and reset arrive on each cable. U.2 wiring only; no SAS or SATA, and a drive of the wrong type should simply stay unpowered.

Power is 12 V from an ordinary ATX supply through one 8-pin PCIe lead. A drive may take 25 W continuously and peak at 4.5 A. Anything else the board needs, including the small 3.3 V auxiliary supply to each drive, is made on the board.

What we need from each slot:

- Inserting any drive, including a second-hand one with more input capacitance than it should have, moves the neighbours' 12 V by less than 0.3 V.
- A shorted drive is cut off alone, and the neighbours stay above 10.2 V.
- Power, clock and reset come up in the order PCIe expects, and nothing drives signals into an unpowered drive.
- Lights for power, fault and "safe to pull", visible from the front past the drives. Our software knows when one is safe and can say so over USB or the cable sidebands.

Pulling without warning must also be harmless. Microcontroller or plain logic is your decision, as is whether the links need signal conditioning.
