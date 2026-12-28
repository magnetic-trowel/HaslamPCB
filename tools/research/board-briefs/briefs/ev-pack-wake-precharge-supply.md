# Isolated wake-up and precharge supply for salvaged EV packs

Our laboratory characterises complete second-life EV packs as stationary storage. Several of them refuse to close their main contactors until the vehicle side already sits near pack voltage. In the car another converter provides that. On our rig nothing does, so I need a small instrument that raises the DC link, holds it steady, and withdraws once the pack has connected.

The link is a 470 µF capacitor bank, fully discharged at the start. The mains-tied inverter is held off it by a separate contactor until we finish. The board should bring the bank to any commanded voltage from 100 to 450 V in 15 seconds or less, then hold within 5 V of the command for up to a minute. If the voltage fails to climb as expected (a short, or something else loading the link), it must stop and report.

Supply is a 12 V lead-acid battery, 9 to 15 V, and I can spare 1.5 A. Our controller speaks CAN at 500 kbit/s: it sends the target and an enable, and wants measured voltage, output current and state in return. An emergency-stop loop (dry contacts, open to stop) must also halt the converter without relying on software.

People handle the 12 V and CAN wiring while the link is live, so treat the barrier as protection for a person, not merely for the electronics.

Three moments worry me.

- **No load.** A cheap board we tried ran away above its setting with only a battery controller attached, and destroyed it. Whatever single part fails, the output may not exceed 480 V.
- **Takeover.** The contactors tie a low-impedance pack of 240 to 450 V straight onto the output, not exactly at our voltage. The board must survive, stop, and afterwards draw less than 100 µA from the pack.
- **Loss of 12 V.** Mid-charge, the bank must fall below 60 V within a minute, unaided. After takeover, the same event must not turn the board into a heater across a live pack.

Topology, means of disconnecting and sensing across the barrier are yours to choose. Output polarity must be unmistakable at the terminals. It lives in a ventilated indoor cabinet at 5 to 40 °C, below 2000 m.
