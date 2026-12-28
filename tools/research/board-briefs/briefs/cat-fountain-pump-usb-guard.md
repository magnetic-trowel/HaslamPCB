# Dry-run guard for a cat fountain pump

The cattery I do maintenance for has fourteen drinking fountains, and I replace a pump most months. The bowl runs dry overnight, or fur blocks the inlet, and the little pump cooks itself.

I want a thumb-sized stick that goes between the USB charger and the fountain's lead: USB-A plug on one end, socket on the other. It watches the pump current, and after about ten seconds dry or blocked it switches the pump off and blinks a bright red light until someone presses the button.

The pumps run on 5 V and take 150 to 350 mA when they're happy, depending on the model, so a fixed threshold won't do. By my meter a dry or blocked one drops by at least a quarter, and one with fur round the impeller goes up by about as much. Holding the button while the pump runs properly should teach the stick what normal looks like. It must remember that when unplugged, and after a power cut the pump should just start again.

The current is choppy and jumps at switch-on, and I don't want false stops from either.

Please don't lose more than 150 mV from plug to socket at 350 mA, or the flow drops. A dead short in a chewed lead shouldn't hurt the stick.

Wet hands will touch it, so I'll put clear heatshrink over the board. No app, no radio.
