# Two-battery servo supply for a 3 m research airframe

Our group measures turbulence with probes carried on a 40 % scale aerobatic aeroplane. Eight digital servos fly it. They now run from one battery through one switch, and the most likely way for us to lose the airframe and a season of data is a tired cell or a cracked connector. We want two 2S packs feeding one servo bus, such that either can short, open or sag without the servos noticing.

Each pack delivers between 6.0 and 8.4 V. We use both lithium-polymer and lithium-iron-phosphate, never mixed. The bus draws 10 A continuously in hard manoeuvres and 30 A for up to one second, and either pack must be able to carry all of that alone. At 10 A we would like less than 100 mV lost between pack lead and servo lead. There is no regulator: the servos accept pack voltage directly. Their signal wires bypass this board.

Servos also return energy. When air loads drive a surface back, assume 5 A pushed into the bus for 20 ms. The packs can't absorb it once reverse current is blocked, and the servos are at risk above 10 V, so the board must deal with it even with both packs freshly charged.

Our acceptance criterion: no single failed component, including anything connected across the bus, may remove servo power. Wiring beyond the board is our problem. We also want no processor or firmware anywhere on it. The on/off switch is a small remote one on a 50 cm lead, and if it breaks, shorts or falls off in flight the power stays on. Switched off, each pack should lose less than 100 µA.

Before flight, and after landing, we need to know which pack is weak. Give each one a lamp readable in sunlight, plus a shared buzzer audible from 5 m. A pack that dipped in flight should still be flagged when we walk up to the aircraft, until it is switched off. The low threshold must suit either chemistry.

The board sits in foam with no airflow, from 0 to 45 °C, next to a 100 cc petrol engine's vibration. We would be pleased with 40 g without the leads. Connectors and switching method are open.
