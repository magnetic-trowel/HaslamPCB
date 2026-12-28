# Clip-on carbon dioxide head for cats and rabbits under anaesthesia

A carbon dioxide trace should show a sharp rise as the animal breathes out, a plateau, and a drop back to zero. With a Labrador it does. With a rabbit taking sixty or more small breaths a minute, our adult-size sensors smear the whole thing into a gentle wave, and the veterinary nursing students I teach learn nothing from it. They are also heavy enough to drag on a cat's breathing tube.

I would like a small, light head that clips over a clear airway adapter between the tube and the breathing circuit, and sends a live waveform down a cable to our teaching monitor. It supplements the ordinary monitoring, it does not replace it.

**How it measures.** Infrared light shines across the adapter through two little windows. Carbon dioxide absorbs around 4.26 µm. One detector element looks through a filter at that wavelength and a second looks at a nearby band where nothing much absorbs, so dirt, spit and an ageing source cancel in the ratio. An engineer colleague has settled two things: the source is a pulsed thin-film emitter in a small metal can, about half a watt on average and one watt during each pulse, and the detector is a dual-element uncooled lead selenide part, also in a can. It needs a quiet bias of some tens of volts, which the board must make. Pulse rate and signal recovery are yours to choose.

**What I need from the trace**

- 0 to 100 mmHg of carbon dioxide, within 2 mmHg up to 40 and within 6 % above that
- rise time, 10 to 90 %, of 80 ms or better for the sensor and its electronics together, so that 100 breaths a minute still shows a proper plateau
- 100 waveform points a second, with delay constant from breath to breath
- usable within a minute of plugging in, and no drift of the zero line that a student would notice over a two-hour operation

**The awkward part.** The detector gives perhaps a millivolt at best, and one mmHg changes it by only a few microvolts. The source beside it is being switched at a couple of hundred milliamps, in step with the very signal we are trying to recover, so any of that pulse that leaks into the detector side looks exactly like light and cannot be averaged away. Lead selenide also changes its sensitivity by a few percent per degree. The source and windows are both warm, on a board the size of two postage stamps. The two detector elements need to stay at the same temperature as each other, and the head needs to know what that temperature is.

**Fog.** Breath is saturated with water and an unheated window mists over in seconds. The adapter windows should sit at about 42 °C, using two small heaters that press against them, up to 0.4 W each while warming up and much less afterwards. These touch plastic next to an animal, with oxygen in the pipe, so there must be a cut-off that stops them well before 50 °C even if the program has crashed.

**Shape.** The adapter drops into a slot, with the source on one side looking straight across at the detector on the other. The slot is 14 mm wide and 16 mm deep. I picture a single U-shaped board of no more than 42 x 30 mm, with the two cans on the inner faces of the arms and lined up with each other to a few tenths of a millimetre. The cable leaves from the closed end of the U. Parts can go on both sides, but the finished case is only 18 mm thick. Everything, without the cable, should weigh less than 25 g. It will be wiped with disinfectant, and the case is sealed, so heat can only leave through the plastic. The theatre is 18 to 28 °C.

**Cable.** Two metres, thin and flexible, soldered to the board with proper strain relief. It carries power and an RS-485 link. The monitor gives 5 V, within 5 % at its own end, and allows the head 500 mA. The wires are fine, so expect to lose several tenths of a volt at the head, moving with the load. There will be electrosurgery in use on the same table; a corrupted second is forgivable, a head that needs replugging is not.

The head should do its own processing and send carbon dioxide values as well as raw channel readings. Calibration constants must live in the head so any head works with any monitor. The monitor sends barometric pressure over the link, so you do not need to measure it. Breath counting and alarms happen there too.

Processor, amplifier scheme, supplies and message format are your choice. The adapter, case and monitor are made separately.
