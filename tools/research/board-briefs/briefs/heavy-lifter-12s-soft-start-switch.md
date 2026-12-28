# Master switch for a 12S heavy-lift hexacopter

Every battery change on our student team's 25 kg hexacopter starts with a bang. It flies on one 12S pack, and we've burnt two sets of main plugs. I need an inline switch that lets us plug in dead, close the hatch, press a button and have the ESCs come up quietly. First flight is seven weeks away and the parts for one board have to stay around 60 dollars.

The pack is 50.4 V full and sags to 36 V in a hard climb. Between the ESCs and their extra capacitors there may be anything from 2 to 8 mF, starting from zero. The bus should be up within two seconds of the button press. The flight electronics hang on the same bus and start pulling about 10 W while it is still rising, which has upset simpler pre-chargers. If the bus is shorted, the switch should give up, stay off and survive someone impatiently pressing again.

After that it carries about 100 A in hover, 150 A continuously and 300 A for three seconds. I'd like no more than 10 W lost at 150 A including the board copper, at 40 °C with some propwash. Transistors that carry this well are often poor at the slow, half-on work of charging, so check both.

It must never open in flight. That beats even protecting itself, so no overcurrent trip once it is on. Dips to 20 V for 10 ms, spikes to 70 V, regen current into the pack, and a button cable that chafes open or shorted must all leave it on. Turning off should take a deliberate action that vibration or one broken wire can't imitate.

Battery negative already reaches the airframe through the battery monitor, so the switch has to break the positive side.

Off, it may take 20 µA from the pack. A light should show charging and on; a faint blink is enough for off. It should also tell us if the switch has failed shorted, before anyone leans over the props.

Pack and ESC leads are 8 AWG, entering at opposite ends. Aim for under 100 g without wires. The button sits on 30 cm of cable. No telemetry, and I'd rather not maintain firmware.
