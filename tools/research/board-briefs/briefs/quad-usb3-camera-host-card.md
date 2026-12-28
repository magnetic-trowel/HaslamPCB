# PCIe card with a separate USB 3 host for each of four cameras

Frames go missing as soon as the third of four USB 3 industrial cameras starts streaming into our inspection PC, because the ports on ordinary cards share one controller. I want a card where each port has its own host controller and no camera can disturb another.

**Data.** PCIe Gen 2 x4 at the edge, fanned out through a packet switch to four Renesas uPD720202 controllers, whose Linux behaviour we already know. Each sits on its own Gen 2 lane and drives one 5 Gbit/s port, with USB 2.0 working too. All four cameras stream together at 360 MB/s each. That leaves only a modest margin on the x4 link, so nothing may train down in width or speed. The card must start without the PC loading firmware into it, and it cannot rely on motherboard slot bifurcation.

**Connectors.** Four Type-A receptacles with M2 locking threads on one full-height bracket. Camera cables are up to 3 m. The card may be no longer than 168 mm. Because the ports spread across the bracket while the x4 fingers sit in one place, some 5 Gbit/s pairs will be long; loss and connector discontinuities deserve real attention.

**Camera power.** Each port supplies 5 V at up to 1.5 A, so 30 W in total. An x4 slot allows 25 W for the whole card, so add an auxiliary 12 V input that mates with a normal PC power supply. If someone forgets that cable, the card must not overload the slot, and an LED should show why the cameras are dead.

Each port needs its own current limit and software on/off control, so I can power-cycle a hung camera remotely. Plugging in or shorting one camera must not move a neighbour's 5 V by more than 100 mV. A shared rail that dips on hot-plug is exactly the fault I am trying to get rid of.

The PC case has slow airflow at up to 50 °C. Six layers are acceptable. Choice of switch, clocking, regulators and auxiliary connector is yours; I can source the PCIe switch separately if the assembler has none.
