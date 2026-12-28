# One PCIe lane over fibre to a card on a floating high-voltage deck

The electronics deck of our electron gun floats at 120 kV, and the digitiser that has to live up there is an ordinary PCIe x1 card. The PC has to stay down here, 100 m of duplex multimode fibre away. Nothing conductive may join the two. We are students with beam time in fourteen weeks, so we get one respin at most.

We want one PCB design with two builds:

- **Host build:** plugs into a desktop PC slot and runs from it, with the SFP+ cage opening through a standard full-height bracket.
- **Deck build:** sits in a metal box, takes 12 V, and has a x1 card slot for the digitiser with the matching SFP+ cage at the box wall.

The optics are ordinary 10G short-reach SFP+ modules, up to 1.5 W each, which we have already checked will pass 5 Gbit/s. The digitiser streams 250 MB/s for hours, so the link has to settle at Gen 2 and stay there. PC and digitiser should each believe they are looking at normal PCIe, with no special driver.

The fibre carries only data, and that is the whole difficulty. Everything else a slot normally provides stops at the optics:

- **Clock.** The PC's 100 MHz reference is spread-spectrum, and it can't cross. Somewhere the PC's wandering clock has to meet a steady one without dropping data.
- **Is anyone there?** A PCIe transmitter feels for a 50 ohm load before it starts talking. Our modules show it nothing, so left to itself it waits forever.
- **Silence.** PCIe goes quiet on purpose while it trains and changes speed. A module may turn that quiet into noise at the far end.
- **Reset.** When the PC resets, the digitiser must too, and it must get one clean reset once its power and clock are good, even though the light chatters while someone seats a connector.

The fibre also adds about 1 µs round trip, more than a slot ever would. We expect to spend evenings on the bench adjusting link settings, so please make that possible without lifting chips.

If the fibre is pulled and refitted, rebooting the PC is fine, but nobody should have to climb up and cycle power on the deck.

The deck supply is ours: 12 V, 5 A, on a 2 m lead that may be plugged in live. We can trim it up a few percent to make up for losses. The digitiser is entitled to what any x1 slot gives, up to 25 W in total. Its analog side runs off those rails, and its last carrier put converter ripple in our data.

We'd like LEDs we can read through a window: power good, light received, link up.

The box has no fan, and the air inside reaches 50 °C. Six layers is our ceiling on cost. The assembler need not stock the main chip; we can buy it ourselves and send it in, provided it is still sold new. What bridges the clocks, whether the deck end needs the same silicon as the host, and how two builds share one outline are your decisions. The high-voltage insulation and the drivers are ours.
