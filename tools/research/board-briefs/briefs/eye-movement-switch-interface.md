# Eye-movement switch for a person who can only move their eyes

Late in ALS, eye muscles often keep working after the hands, face and voice have gone. Camera gaze trackers serve many of these people well, but they need a lamp, a clear view of the face and a screen in front of it. Our rehabilitation lab wants a second route: read the eyes electrically, from skin electrodes, and turn a deliberate look left, right, up or down, or a firm double blink, into something other equipment can use. It must work in the dark, for hours.

**The signal.** The eye is a small battery, cornea positive with respect to retina. When it turns, electrodes beside the eyes see a horizontal voltage change, and electrodes above and below one eye see a vertical one. The change is about 5 to 20 microvolts per degree. A comfortable glance of 25 degrees therefore gives a few hundred microvolts, and it stays there as long as the person holds the gaze. That plateau is the information we want. An ordinary AC-coupled amplifier turns it into a blip and loses it, which is how our student prototype failed.

Underneath sits the electrode offset. Two gel electrodes on skin can differ by up to 300 mV and wander over minutes as the gel settles. The board must digitise the horizontal and vertical channels down to true DC with that offset present, without saturating and without anyone turning a trimmer. I accept that skin drift is real and that firmware will have to re-centre using blinks and rapid eye movements. I don't accept the electronics adding to it:

- input noise under 3 µV peak to peak, from DC to 30 Hz, inputs shorted at the sockets;
- own drift under 5 µV over an hour while the room warms by 5 °C, tested with 50 kilohm resistors in place of the skin;
- at least 250 samples per second, both channels sampled together.

The resistor test is deliberate. Electrode contact ranges from 5 to 100 kilohm, differs from one electrode to the next, and changes as gel dries, so any current the inputs draw becomes a false eye movement.

**The person and the leads.** There are five electrodes: two at the temples, two above and below one eye, and a fifth for the body reference on the forehead or behind the ear. They use the standard 1.5 mm touchproof sockets that biopotential leads come with. The leads are 1 m long, unshielded, and lie across a bed with an electric mattress pump, a ventilator and mains wiring nearby. Mains pickup on the body can be thousands of times larger than the signal. The board should detect a loose or dry electrode and report which one, without that test disturbing the slow measurement.

**Outputs.** Four switch closures on 3.5 mm mono jacks, the kind used by adapted toys, call bells and speech devices. Each must be floating, isolated from the other three and from everything else, indifferent to polarity, and good for 24 V and 500 mA. All must be open when the board is unpowered, resetting, or has lost an electrode. A USB-C port carries the raw samples and events to a computer, and also powers the board from 5 V. The closures must work when the USB source is only a phone charger. Please stay under 300 mA.

A carer needs one button to re-centre, a control for sensitivity, and a few lights: power, electrode fault, one for each output. Lights that blink in the dark beside someone's face are cruel, so make them dimmable to off. From the eye reaching its target to the contact closing should take no more than 150 ms, most of it for the decision, so the electronics and filters shouldn't use more than about 50 ms.

**Safety.** This person cannot pull an electrode off. The electrode side must be isolated from USB and the switch jacks to the standard of two means of patient protection at 240 V mains, because the laptop, charger and call system at the other end are not under our control. No single component failure may push more than 50 microamps through any electrode, and that includes whatever drives the body reference. The isolated supply for the electrode side sits centimetres from microvolt inputs, and its switching current has only the patient to return through if you give it no better path. We have seen that as a slow offset that changed with load.

It will live in a small plastic box clipped to a bed rail, wiped daily with disinfectant. Electrode sockets belong on one end, everything else on the opposite end, so that nobody can plug the wrong thing into the wrong side.

This is a research prototype used with staff present, alongside the person's normal call bell and never in place of it. The microcontroller, converter, isolation method, output switch type and which side of the barrier does the thinking are open. No radio is needed. Firmware beyond a simple bring-up test is ours to write.
