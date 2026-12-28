# Independent satellite locator for a week-long balloon payload

This board is the independent locator for a 10 kg atmospheric instrument that stays up under a balloon for about seven days at 18 to 35 km. It shares no power or signals with the flight computer, and it must still tell us where the payload is when everything else has died, including after a landing that leaves the box upside down in a field. It succeeds if we get a position every ten minutes in flight and can walk to the box afterwards.

**Fixed by us**
- Iridium 9603N short-burst modem. We own several, with service contracts. It plugs onto the board and brings its RF out on a miniature coax jack.
- Four passive antennas: an Iridium patch and a GNSS L1 patch on the top face of the foam box, and the same pair on the bottom face. Each has a short coax lead to the board.
- Lithium iron disulfide AA cells, six at most. They are easy to ship and work in the cold.

**Operation**
- Every ten minutes: get a GNSS fix, log it, send position, altitude, battery voltage, and board and pack temperatures in one message, then sleep. Retry a failed session sensibly without draining the pack.
- After landing: drop to one report every six hours for two more weeks.
- Work out which way up the box is and use the antenna pair facing the sky. If that pair gets no result, try the other.
- Keep the full track in non-volatile memory, readable over USB on the bench. USB must also run the board without the cells fitted.
- Low-power microcontroller of your choice. Recovery from a hung modem or receiver must not need a person.
- A pull-pin contact holds the board off before launch, drawing microamps at most. An LED visible at the box wall shows that the first fix and first message succeeded.

**GNSS**
- The receiver must have documented operation to at least 40 km. Many stop reporting above 18 km.
- 10 m accuracy is plenty. Time to first fix matters more, because it costs energy.

**Power**
- A successful Iridium session takes roughly 14 J at 5 V and a failed one nearer 19 J. A week is about 1,000 sessions, so expect 6 to 7 Wh from the cells for messages alone, with the receiver on top.
- The modem needs 5 V and pulls about 1.5 A in bursts of around 10 ms.
- Foam and self-heating should hold the electronics above -40 °C, but the pack can touch -50 °C, below its rating. Assume the cells give half their room-temperature capacity, sag badly, and must never be asked for more than about 250 mA. Something else has to supply the bursts, and it is cold too.

**What worries us**
- The modem transmits 1.6 W at 1616 to 1626.5 MHz. GPS L1 is at 1575.42 MHz, only 41 MHz from the bottom of that band, and the two patches on each face are only centimetres apart. Assume no more than 15 dB of isolation between them. That puts well over 10 dBm on the GNSS input during a burst, enough to damage many receivers and not merely deafen them. We don't need fixes while transmitting, but the receiver must survive thousands of bursts and recover quickly.
- Any protection ahead of the receiver also costs weak-signal sensitivity, so we want to see that trade explained.
- Loss between modem and antenna is lost link margin. Keep the board's share under 1 dB, antenna selection included. All the RF paths are 50 ohm.
- The burst current and the converter that supplies it are on the same small board as a receiver listening below -140 dBm.

**Mechanical and environment**
- Board no larger than 100 x 80 mm, to fit the foam pocket. The whole locator, cells and antennas included, has a 300 g allowance.
- Air pressure falls to a few millibars, so there is no convection to rely on. After landing, expect condensation, rain and a hard knock. We will conformal coat the board; connectors and the modem need positive retention.

Cell arrangement, power conversion, burst storage, RF switching and filtering are open. No cutdown control, no command uplink and no heater.
