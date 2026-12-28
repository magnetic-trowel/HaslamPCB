# Carrier for a 5G modem that doesn't fall over when everyone logs on

On race weekends our youth sailing club sets up in a field or on a slipway with no wired internet, and about sixty people depend on one 5G modem for results, safety messages and entry payments. The modem is a Quectel RM520N-GL, a 30 x 52 mm M.2 Key B card, plugged into a small Linux box over USB.

We have been through two cheap USB adapters. Both work beautifully on the bench. Then the network gets busy, the modem transmits hard, its supply sags and it reboots, and I have thirty teenagers telling me the Wi-Fi is broken. I would like one adapter board that simply never does this.

**What plugs in**

| Side | Connection |
|---|---|
| Computer | USB-C receptacle, 5 Gbit/s plus USB 2.0, cable up to 1 m, must work whichever way up it is plugged |
| Modem | M.2 Key B socket for the 3052 card, with a proper hold-down |
| SIMs | two nano-SIM holders, both wired to the modem, which chooses between them itself |
| Extra power | 9 to 24 V DC jack: a 12 V sealed battery or an old laptop brick |
| Antennas | four thin coax leads from the modem to connectors on the case, not on the board |

**Power, which is the whole point**

The modem accepts 3.135 to 4.4 V and switches itself off the moment it dips below the bottom figure. Its maker asks for a supply good for 3 A continuously and at least 4 A at peak with under 100 mV of ripple, and the guide for the older model says 5 A. Please design for 3 A continuous and 5 A bursts at about 3.7 V, with the voltage measured at the socket while the load jumps from idle to full. In practice the average is far lower: the published figures top out around 1.5 A in the busiest band combinations.

A plain USB 3 port only promises 0.9 A at 5 V, or 4.5 W. The bursts are over 18 W and even the busy average is more than 5 W, so that port cannot run this modem at full tilt. A USB-C port that advertises 3 A can carry the average, but not the peaks unaided. What I want is this:

- With the DC jack live, all modem power comes from there and the computer's port is left alone.
- With USB only, the board finds out what the port offers. At 3 A it runs, never drawing more than its share from the port, and covers short bursts itself. Assume bursts of up to 5 ms, with the average staying under 2 A.
- With any weaker port, it keeps the modem off and lights a red LED.
- If the DC plug is kicked out while a 3 A USB port is connected, the modem carries on without a reset. Neither input may ever push current back into the other.

Batteries get connected backwards here, and a laptop brick at 20 V gets plugged in live. Neither should do damage. Plugging in must not trip the computer's port.

**Things I would worry about**

The fast USB 3 signals make radio noise right across the bands the modem listens to, and the USB-C connector is only a few centimetres from four antenna leads. The modem's power converter is another noise source in the same neighbourhood. I will compare signal quality on a weak mast with the USB 3 link busy and then forced down to USB 2.0, and I hope to see no real difference.

The modem gets hot. There is no fan and I do not want one, because the box sits on a table in the sun, perhaps 40 °C around it. The case is extruded aluminium, so please leave the modem's top clear for a thermal pad to the lid, and keep the supply's own heat from adding to the modem's. The board can be up to 100 x 70 mm. USB, DC and the SIM slots go on one short end where the volunteers can reach them. The antenna connectors are on the other end of the case.

SIMs get swapped by cold hands on dry windy days, so protect those contacts, and the USB ones, from static.

**Small extras**

One LED each for power good, weak supply and modem network activity. A recessed reset button. A jumper to force USB 2.0 would help fault finding.

I don't need a microcontroller, but if you think the power decisions are easier with a tiny one, that's fine provided nobody has to install anything to use it. No Ethernet, no Wi-Fi and no battery charging on this board. Which converter, how the two inputs are combined and how the burst energy is stored are all yours to decide. Four layers is what I have budgeted for.
