# One-button power board for a two-cell AA handheld

This is the power section for a small handheld instrument. It replaces a slide switch with one tactile button. The processor lives on another board.

**Interfaces**

- Two AA cells in series, alkaline or NiMH, through spring contacts wired to the board
- The button, mounted on this board and reachable from outside the case
- A small connector to the processor board carrying 3.3 V, ground, a "button is pressed" signal, a "finished, switch me off" signal (both 3.3 V logic), and a way to measure the cell voltage

**Supply**

3.3 V within 3 %, 120 mA typical, with 300 mA peaks lasting up to 100 ms when the display and radio run together. It must start with 2.0 V at the battery terminals and keep running down to 1.8 V, peaks included. At that point the cells are delivering well over half an amp, so every tenth of a volt lost before the converter comes straight out of the battery life.

**Behaviour**

1. Off: press the button and the 3.3 V comes up at once. The processor doesn't have to do anything to stay on.
2. On: a press only tells the processor. It saves its data, which can take two seconds, then asks for power off.
3. Processor hung: holding the button for about eight seconds cuts the power regardless.
4. Cells fitted or changed: always off, every time, until someone presses the button. Spring contacts chatter as a cell slides in and must not count as a press. Fitting cells with the button held down is the one case I leave to you.
5. Cells in backwards: no damage and no meaningful current, for as long as they stay there. Both cells may be reversed, and somebody will press the button while they are.

One press gives one event. The button bounces, and people press it slowly or with a thumb that slides off. The processor asking for power off while its own supply collapses must also end cleanly off, not in a restart. When this board is off, the 3.3 V output must be properly dead, with nothing trickling through from the cells or back in through the signal wires.

**Off current**

Below 5 µA from fresh cells at room temperature, everything included, and that covers the battery-measuring connection. The unit may sit in a drawer for two years and still has to start. If it is squeezed in a bag with the button held for a day, I'd accept 50 µA during that day.

**Physical**

It fits under the battery holder, so 40 x 20 mm at most, with parts on one side only and nothing above 3 mm except the button and connector. The button is at one short end. It is touched by dry hands in winter, so it should survive an 8 kV contact discharge without damage and preferably without switching on. Use from -10 to 50 °C. Two layers.

I looked at dedicated push-button controller chips and don't want one: they cost more than the rest of the board and come from a single source. I'd also like to avoid adding a second microcontroller just for this. Ordinary logic, transistors and a converter with several equivalents would suit me. How the on state is remembered, how the reverse protection works and whether anything needs its own small supply are up to you. No charging and no USB.
