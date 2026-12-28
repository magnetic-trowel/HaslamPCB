# Plant-watering board for a micro:bit on a classroom windowsill

My class of ten-year-olds grows beans on the windowsill and learns to code on the BBC micro:bit. I'd like the two to meet: the children write the program, the micro:bit reads the soil in two pots, and a small pump waters them from a jug. I need eight identical boards that survive a term.

The micro:bit pushes into an edge socket (the usual 80-way, 1.27 mm type) and must stand so the class can see its lights and reach both buttons. It has to come out again without a struggle, because the same micro:bits are used for other lessons.

**What plugs in**

- One little submersible pump, sold as 3 V. It takes about 200 mA running and 600 mA for a moment as it starts.
- Two soil probes, each a pair of metal prongs on half a metre of wire. Wet compost is a few hundred ohms and dry is tens of kilohms or more.
- Three AA cells, with an on/off switch.

Our worksheets already use P0 and P1 for the soil readings and P2 for the pump, so please keep those. The probes corrode quickly if they are powered all the time, so they should be live only while a reading is taken. The program can control that from any other pin that doesn't disturb the display or the buttons.

**What goes wrong at the moment**

We tried this with loose modules. With fresh cells it worked. After a few weeks the micro:bit restarted every time the pump came on, which made the program begin again and start the pump again. The children thought this was very funny. Tired cells can have an ohm of internal resistance each, so 600 mA pulls the whole pack down by nearly 2 V. I'd like the micro:bit to ride through a pump start even with cells down to about 1.1 V each at rest. If the pump then starts a little lazily, that is fine.

Fresh cells are the opposite problem. Three of them give 4.8 V, and the micro:bit must never see more than 3.6 V.

**Children being children**

Somebody will put the cells in backwards. Somebody will leave the USB lead connected to a laptop while the batteries are in, and neither supply should push current into the other. The laptop shouldn't end up running the pump through the micro:bit. The pump must stay off while the micro:bit is starting, being reprogrammed, or missing from its socket. A mistake in a program may empty the jug, which holds half a litre, and I can live with that.

There will be water about, and wet fingers. Please bring the pump and probe wires out along one edge, away from the cells and the micro:bit, on terminals that small hands can manage with a screwdriver. The board sits flat on the sill, which is 120 mm deep, and nothing sharp should stick out underneath.

We switch off at home time, and a set of cells should last at least a week of lessons. No sound, wireless or extra display is needed; the micro:bit has those. Two layers and ordinary parts, please, since the school is paying. Whether the AA holder is on the board or on a lead is up to you.
