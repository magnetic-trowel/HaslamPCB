# Three-phase submeter for heat pumps, with shunts instead of transformers

Twelve buildings in our housing co-op share heat pumps, and we split the cost by meter readings that people have to trust. Our present meters use current transformers mounted beside contactors and motors, and their readings wander. We'd like a DIN-rail meter that uses shunts. It is for our own cost sharing, not utility billing.

The supply is 230/400 V, 50 Hz, three phases and neutral, up to 80 A per phase. I want active energy within 1 % from 0.25 A to 80 A, at power factors down to 0.5, plus voltage, current and power for each phase once a second.

The shunts are 200 microohm manganin bars with copper tabs, one per phase, bolted into the cable clamps. The 80 A stays in the bars; the board gets their sense tabs, a separate voltage tap on each bar, and a neutral lead. The sense voltage is 16 mV at full load and 50 µV at 0.25 A, on a conductor swinging with the mains. Each phase's measuring circuit therefore has to float with its own phase, insulated from the other two and from the low-voltage side.

A shunt ignores stray fields, but its sense connection doesn't. With 80 A in the neighbouring bar, a loop of a few square millimetres can pick up microvolts at exactly 50 Hz, and no filter will remove that. The bars also give off almost 4 W between them. I've read that miniature isolated converters can radiate badly.

Outputs are RS-485 Modbus on a 200 m cable shared by up to 32 meters, and an isolated S0 pulse output (open collector, up to 27 V) at 1000 pulses per kWh. Residents will handle both, so they need reinforced insulation from the mains.

The meter powers itself from the phases and must keep running with any one or two of them missing. Totals must survive a power cut. A few LEDs and an address button; no display.

The box is six modules wide and leaves room for a board of 100 × 85 mm, with mains along one long edge and signals along the other. Cupboards reach 45 °C. Converters, processor and supply are your choice.
