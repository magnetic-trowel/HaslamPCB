# Two analog oscillators in one Eurorack module, with FM that goes cleanly through zero

I'm replacing a module I loved. It was a dual analog oscillator that has been out of production for years, and mine died last winter with a potted sub-board nobody can repair. What made it special was that you could push one oscillator into the other as hard as you liked, and the note stayed the note. The digital ones I've tried since do the trick, but they don't behave like it when both halves modulate each other. So I'd like to build a new one, with the parts in the open this time.

It is two identical triangle-core oscillators, A and B, behind one panel. When FM drives the frequency down past zero, the oscillator has to actually run backwards and come out the other side, not stall or bounce.

Panel, for each oscillator:

- knobs for coarse pitch, fine pitch, FM depth and pulse width
- inputs for 1 V/octave pitch, linear FM, pulse-width CV and sync
- outputs for sine, triangle and pulse

With nothing plugged into an FM input it should receive the other oscillator's sine, so the two cross-modulate without cables. All jacks are 3.5 mm mono. Outputs are the usual 10 V peak to peak centred on ground, and must put up with being shorted or patched into another output. Inputs are about 100 kΩ and must survive anything between the ±12 V rails. FM inputs are DC coupled, because I also modulate with slow envelopes.

**Tuning.** I play these from a keyboard next to other oscillators, so tuning is most of the job. After trimming and a 20 minute warm-up I want each one within 3 cents over the five octaves from 55 Hz to 1760 Hz, and usable, say within 10 cents, over the eight octaves from 27.5 Hz to 7 kHz. If the room then changes by 10 °C, stay within 8 cents over the five octaves. One cent is only 0.83 mV at the pitch input, so references, trimmers and whatever sums the pitch voltages all count. The case is warm at the top and there is nearly always a hot power supply or a digital module beside it, so one side of the board can run several degrees warmer than the other.

**FM.** At full depth, 1 V into the FM jack should shift the frequency by its own unmodulated value, so a 5 V peak signal swings it from six times forward to four times backward. FM should stay flat to beyond 10 kHz. The test I care about is this: A at 440 Hz, B as a clean sine modulator, turn A's depth from zero to full, and the perceived pitch moves by no more than 5 cents. That is mostly a fight with DC. Three cents is about 1.7 mV of offset at full depth, and an uneven or late reversal around zero does the same damage. A trim for this is fine as long as it stays put.

**Two on one board.** This is where I expect trouble. Each oscillator has comparator and pulse edges tens of nanoseconds long, and each also has a timing capacitor and summing points working with microamps, falling to nothing as FM passes zero. If edges from one reach the other, they pull into step when tuned close together, and that slow beating is half the reason to own two. I want to set them near 440 Hz with FM off and hear a 0.2 Hz beat roll evenly without locking. The reversal itself shouldn't be audible as a click or a buzz in the sine either.

**Power and size.** Eurorack ±12 V on the normal keyed 16-pin ribbon header, protected against being plugged in backwards. Don't rely on the 5 V pins; one of my cases doesn't have them. The rails are shared with digital modules and carry tens of millivolts of hash, and they move a little when other modules switch. None of that should reach the pitch. Up to 100 mA per rail is acceptable.

The module may be up to 20 HP wide. I'd like one board parallel to the panel, with the knobs and jacks soldered to it and the electronics on both faces, no more than 110 mm tall to clear the rails, and no deeper than 30 mm behind the panel with the ribbon fitted. Tuning trimmers must be reachable from the back while it runs.

How you build the core is open, whether around a current oscillator chip or from transistors and op-amps. Just tell me if anything can't be assembled with the rest; I can solder a small QFN myself, but I don't want salvaged or long-discontinued parts again. I don't want a microcontroller, auto-tuning, a saw output or an output mixer in this one. Please send the trimming order with the design, since I'll be doing it with a bench meter and a frequency counter.
