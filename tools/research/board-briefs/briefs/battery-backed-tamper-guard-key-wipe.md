# Tamper guard that holds a key and destroys it when the box is opened

The battery-backed security modules that hold the disk keys in my sealed appliances (a signing server, an offline backup box) are failing, and nobody makes them any more. Each box contains a single-board computer with an encrypted disk. I want a board that replaces it: it keeps a 32-byte key for years, gives it to the computer at boot, and forgets it for good the moment somebody interferes with the box.

**What it watches**
- Two lid switches, on leads up to 200 mm.
- Two mesh loops glued inside the enclosure. Each is a few hundred ohms of fine trace, ending in a resistor of whatever value you like up to 1 MΩ. A cut, a short, a bridge from one loop to the other, or a partial bypass that shifts a loop's total resistance, end resistor included, by 20 % must all count.
- Light, since the inside is normally pitch dark.
- Temperature at the key store: trip below about -15 °C or above 75 °C. Chilled memory keeps its contents after power is gone.
- The battery leaving its sane range in either direction, and the 5 V supply going too high. The 5 V disappearing is normal.

**How fast.** Lid, mesh, light and supply faults must be recognised within 1 ms; temperature can take a second. Once the decision is made, the key must be unreadable within 100 µs, by hardware that doesn't wait for firmware to wake or for a clock that may have been stopped. It has to finish even if the main supply and the battery are both shorted at that instant.

**Power.** One replaceable lithium cell, 3.6 V thionyl chloride, half-AA, 1200 mAh nominal. I need five years with the main supply off, and after allowing for ageing that leaves about 20 µA. Please aim for an average under 10 µA with everything armed. These cells sag when asked for a sudden pulse after years of trickle, which is exactly when the wipe happens. When the appliance is running, 5 V from the computer should carry the load. Changing the cell means opening the box, so I accept a wipe then and will load the key again.

**The computer side.** I2C at 3.3 V on a six-pin header, with an interrupt line. That side belongs to the attacker as much as to me: it may be glitched, powered down, or driven while the guard is on battery, and none of that may feed the guard, freeze it, or drain the cell. After a wipe I want to read which sensor fired. Arming should be a deliberate act.

**False alarms.** A false wipe costs me a day restoring from backup, so I want none in the five years. The boxes live at 5 to 45 °C, sometimes in damp cellars, and people put their phones down on the lid. A film of moisture on the board must not pass for a bypass, nor a phone call for a cut.

Any microcontroller is fine, as is a chip with tamper inputs and erase built in. The board mounts inside the box, at most 60 x 50 mm, cell included. The mesh itself and any certification are not part of this.
