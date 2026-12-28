# Dynamo headlight board with standlight, no battery and no processor

Bicycle headlights are potted lumps you throw away when one part fails, which is no use to me halfway through a long unsupported tour. I'd like a board that goes into my own machined lamp housing, runs from the front hub dynamo and nothing else, and can be repaired by a radio shop in a small town with an ordinary soldering iron. That means no microcontroller and no programmed parts. It also means no leadless packages and nothing smaller than 0805 or SOIC-type leads, with through-hole parts wherever they fit.

## What it drives

**Headlight.** One white power LED, about 3 V at half an amp, on its own 20 mm metal-core disc. The disc is screwed to the front of the housing and connects by two short leads, so its heat is not your problem. My reflector suits a single LED, so please don't go to two in series.

**Tail light.** One bare red LED, about 2 V, wanting roughly 50 mA, on 1.8 m of thin two-core wire along the frame. That wire gets pinched, soaked and snapped. Open or shorted, it must not put the headlight out, and if the headlight LED dies the red one must stay lit.

**Switch.** A waterproof on/off toggle on the housing, two wires. Off also turns off the standlight, because I sleep next to the bike.

## The source

A normal 6 V, 3 W hub with 28 poles, in a wheel of 2.1 m circumference. It gives about 28 Hz AC at 15 km/h, 9 Hz at a walk and around 100 Hz on a mountain descent. It behaves more like a current source than a voltage source. Once I'm rolling it pushes 0.5 to 0.6 A into almost anything, but at walking pace it only makes a few volts, and every diode in the path comes straight out of that. With nothing connected, a fast hub can reach something like 100 V.

## How it should behave

- First visible light at about 5 km/h, usable by 10.
- By 8 km/h the beam must not go dark between pulses. If the dimmest moment is at least a third of the brightest, I'll be satisfied.
- From 15 km/h upward the LED should be getting nearly all the hub has to give, which is about 1.5 W with one LED.
- When I stop, a standlight takes over with no visible gap: about 10 mA in the white LED to start with and still at least 3 mA after four minutes, with the red one glowing visibly too. It runs from a supercapacitor, not a cell.
- The standlight should be fully charged after five minutes at 15 km/h. A flat capacitor must not hold the lamp dark when I set off, as my last homemade one did.

## What worries me

The LED lead coming off at 60 km/h. Without a load, the voltage climbs until something dies, and if it has charged up a smoothing capacitor on the way, the LED is destroyed when the lead touches again. I want the board to ride out an open LED for a full twenty-minute descent, with the hub pushing 0.6 A the whole time, and work normally as soon as the lead is back. Whatever holds the voltage down does so in a closed housing, so please work out how hot it gets.

The same thought applies to the switch in the off position. You can leave the hub unloaded or not, but tell me which you chose and what it costs in drag or voltage.

The supercapacitor is the other puzzle. With one white LED conducting, the supply sits near 3 V, and that is an awkward level both for charging the capacitor and for getting four minutes back out of it. I haven't settled on a cell type or voltage. It must stay inside its rating at every speed and with any single wire off.

## Fit and surroundings

The housing is a turned aluminium tube, so the board is round, 54 mm at most, with parts up to 25 mm tall behind it and 3 mm in front. Two M3 screws hold it. All wires leave from the back: two from the hub, two to the tail light, two to the switch, and the two for the LED disc. I'd like solder holes big enough for 0.75 mm² wire with some way of tying each pair down, because plugs shake loose on gravel.

It sees rain, condensation, road salt and constant vibration, from -15 to 40 °C outside. I'll varnish the board once it works.

Two layers, please, with part values printed next to the parts. A few test points with the expected voltage written beside them would make a stranger's repair much easier.

## Yours to decide

The rectifier, the way overvoltage is handled, the standlight circuit and the smoothing are all open. I don't need a high-beam mode, USB charging, or approval for German roads.
