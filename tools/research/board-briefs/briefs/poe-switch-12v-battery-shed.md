# Eight-port PoE+ switch that runs straight off a 12 V battery

Work vans, boats and the odd incident-command trailer now all want cameras, a couple of Wi-Fi access points and a desk phone, fed over the network cable. When I fit one out today, that means an inverter and a mains PoE switch, and it all falls over when somebody runs the winch. I want one box that bolts to a bulkhead and takes two fat wires from the battery.

**Network side.** Eight RJ45 ports, 10/100/1000, plain unmanaged switching. Any port can feed a standard PoE or PoE+ device, up to 30 W at the port. The whole box has 120 W to share. If I plug in a laptop or an old printer, it must get data and no voltage. Satellite dishes keep their own power brick, so ignore non-standard PoE. Some camera runs are 30 m, up a mast and out in the weather.

**Battery side.** Nominal 12 V, negative tied to the chassis or the engine block. What really turns up at the terminals:

- 11 to 14.8 V most of the time.
- Down to 9 V for up to a minute with a winch or fridge compressor running. I still want the full 120 W then. That's around 15 A.
- Down to 6 V for a quarter of a second at engine start. The powered devices may drop, but the switch itself should ride through and bring them back without help.
- 35 V for nearly half a second if a battery lead falls off while the alternator is charging, and somebody will jump-start from a truck at 24 V.
- Connected backwards, sooner or later. A blown fuse is fine, a dead box isn't.

**Going flat.** When the battery is running down I want ports to drop off one at a time, port 8 first and port 1 last. Judge it over several minutes, not on a dip. Once everything is shed and the battery is still falling, the box should turn itself off and draw next to nothing, under 5 mA. Things come back as the battery recovers, without flapping on and off. Lead-acid and lithium iron phosphate need different settings, picked with a small switch inside.

**Things that worry me.** The PoE side has to be properly isolated from the battery and the chassis, to the usual 1500 V rating for Ethernet gear. My outdoor cameras have metal bodies clamped to a mast that is also battery negative. Then there's a big, fast-switching converter in the same small box as eight gigabit ports. On boats the VHF aerial may be two metres away, and I can't have the box raising the noise on channel 16, 156.8 MHz.

Heat is the other one. Fans die of salt and dust, so the case is a sealed aluminium box screwed to a wall that can reach 50 °C, and at full load I'd guess close to 20 W has to get out through the metal.

All eight network sockets go along one long side, with battery terminals for 6 mm² cable well away from them. I'd like a link light and a PoE light per port, plus one light that shows battery state. It has to fit a case about 220 x 140 mm inside. How you build the converter, which chips do the switching and feeding, and what decides the shedding is up to you.
