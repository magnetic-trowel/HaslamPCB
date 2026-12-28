# Four-phase electrode board for pushing yeast around

Live yeast, dead yeast and plastic beads move differently in a travelling electric field, and our community lab wants to sort them.

The board carries a 10 x 10 mm patch of bare gold-plated stripes, 0.1 mm wide with 0.1 mm gaps. A glass flow cell the size of a microscope slide clips on top and we watch from above through a microscope. Successive stripes need sine waves 90 degrees apart, repeating every four. Swapping the order over USB should reverse the travel.

I'd like 10 kHz to 10 MHz, adjustable up to 20 V peak to peak at each stripe, dropping to 10 V above 1 MHz. Particles change direction at particular frequencies, so phase errors or a lumpy sweep would fool us. Within 3 degrees and 5 % between phases, please, measured at the stripes.

We use nearly salt-free water, about 10 mS/m. My guess is 200 pF per phase including wiring, so tens of milliamps at the top end. Any DC eats the electrodes and makes bubbles; under 10 mV would be good.

Some connections must cross, which I suspect spoils the matching. The amplifiers mustn't warm the sample by more than 3 °C either.

Power is a 12 V, 2 A brick. Nothing within 25 mm of the patch can stand above 3 mm, or the objective hits it.

How would you generate and amplify the phases?
