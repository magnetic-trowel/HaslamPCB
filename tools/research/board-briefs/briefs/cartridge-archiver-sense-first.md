# Standalone cartridge archiver with five slots

Hi,

The batteries that keep the saved games alive in old cartridges are dying, and our museum has about two thousand of them. Volunteers need to copy each ROM and its save to a memory card before the saves are lost. Most are not technical, so it has to be: insert cartridge, read the screen, press the button, take it out.

**Slots**

| Slot | Contacts | Supply |
|---|---|---|
| NES | 72 | 5 V |
| Super Nintendo | 62 | 5 V |
| Mega Drive | 64 | 5 V |
| Nintendo 64 | 50 | 3.3 V |
| Game Boy, Color and Advance | 32 | 5 V or 3.3 V |

The last row is the nasty one: two generations fit one slot and need different voltages. Applying 5 V to an Advance cartridge could destroy the only copy of somebody's game.

**Look before powering**

Our collection includes corroded, repaired and bare-board cartridges, and people put them in backwards. Before giving a slot real power, the board should work out which slot is in use and check for shorts or reversed insertion using no more than 10 mA in total. It then chooses the voltage and powers up with a limit of about 0.5 A, off again within a millisecond of a fault. If two slots are occupied it should refuse and say so. Please make this safe in hardware as well: a firmware crash must not be able to put 5 V on a 3.3 V cartridge.

**Speed and saves**

The largest Nintendo 64 cartridges hold 64 MB and should copy in under two minutes, verification excluded. We also want to write a save back after changing a battery, on the 5 V families too, so the bus works in both directions. Somebody will pull a cartridge out in the middle. That must not harm the board or scribble over the save while the supply collapses, and the same goes for losing input power.

**Power and controls**

USB-C at 5 V from a wall adapter or power bank, under 1.5 A in total. The banks we own sag to about 4.6 V on their long cables, yet 5 V cartridges should still see 4.75 to 5.25 V. They also switch off when the load is too light. There should be a full-size SD card slot, a small display, three buttons, and USB data on the same connector for firmware updates.

**Mechanics**

It sits on a table with the cartridges standing upright. Shells are much wider than their contacts, and tired volunteers push hard, so allow for both. Slot connectors are awkward to buy and the pitches differ between families; NES is 2.50 mm, not 2.54. I'm happy to solder those five myself if you tell me exactly which ones. All controls go along the front edge.

**What worries me**

There are nearly three hundred slot contacts. Any idle slot that shares a signal hangs on it as extra wiring, and old mask ROMs are weak drivers. A 5 V chip must never push into 3.3 V logic, and nothing may leak into a cartridge whose supply is off.

The controller, whether and how the slots share signals, and the way you sense a cartridge are up to you. Other consoles, cartridges that need a console's lockout chip or video signals to run, and flashing blank cartridges are out of scope.

Thanks!
