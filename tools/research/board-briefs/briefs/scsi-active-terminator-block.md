# Active SCSI terminator that brings its own power

Interfaces first:

| Side | What it is |
|---|---|
| Bus | 50-way 2.54 mm shrouded male header, standard single-ended internal pinout, plugged into the last connector of the ribbon |
| Power 1 | Termination power from the bus, 4.0 to 5.25 V when the host supplies it |
| Power 2 | USB-C, 5 V only, no data |
| Indicators | One light per source, showing which one is actually in use |

It is for people putting solid-state drives into old Macs and samplers. Some of those hosts, the Mac Plus for one, provide no termination power at all, and others sag. The old passive packs make that worse by burning about 160 mA with the bus idle. This block should draw under 10 mA with all lines released, lights included.

Electrically it is plain active termination: 18 signal lines, each through 110 ohms to 2.85 V, within 3 % at any load. With every line pulled to 0.5 V that supply sources 385 mA. Some newer drives actively push lines high instead of letting go, so it also has to sink up to 150 mA without the voltage climbing. It must hold regulation from the 4.0 V end of the bus supply, after whatever selects between sources, leaving little over a volt.

If USB is present, use it and leave the host's supply alone. Neither source may ever feed the other, even with the Mac off or one being connected live. Someone will also plug the ribbon in backwards. That must not burn the block or the host's fuse.

Bus speed is up to 10 MB/s. Up to 18 lines can switch together, and the 2.85 V must not bounce when they do.

It hangs in mid-air inside a warm, often fanless case, so size it like a connector: 76 x 30 mm at most (the header alone is 71 mm long), 15 mm tall including the header. At worst it gives off about 2 W; nothing touchable should pass 85 °C with 45 °C air around it.

Dedicated terminator chips are mostly out of production. Don't rely on one unless it is in stock. Two layers preferred. No differential SCSI or 68-pin wide buses.
