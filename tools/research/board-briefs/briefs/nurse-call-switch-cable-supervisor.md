# Supervised nurse-call adapter for special-needs switches

**Problem.** Patients who can't press the standard call button get a breath, pillow or cheek switch on the wall call socket. If its plug falls out, nobody is told and the patient can't call.

**Needed.** Small inline box. Passes on presses. Places a call itself if the switch lead fails.

**Switch side**
- Ordinary, unmodified ability switches: a plain normally open contact, 3.5 mm mono plug.
- Up to 5 m of extension lead from the box. A passive adapter at the far end takes the switch's plug. Make it a snap-off piece of the same board.
- Faults to catch: extension cut, unplugged or shorted; switch plug out of the adapter.
- The switch's own moulded lead can't be checked beyond its plug.
- Worn contacts reach 200 Ω closed. Damp connectors leak, down to 100 kΩ. Neither may cause a wrong answer.

**Wall side**
- Flying lead to the call socket. Some sites need a contact that closes to call, others one that opens. Selected inside the box, not by the ward.
- Wall voltage and polarity unknown: up to 30 V, AC or DC, 100 mA. Output must float from everything else.

**Behaviour**
- Press: call within 100 ms, held at least 1 s.
- Fault: call within 2 s, held until fixed. Red lamp, so staff can tell it from a press.
- Knocks on the lead must not call. Wards stop answering boxes that cry wolf.
- Dead or removed battery must place a call, in either contact setting. Low battery: lamp and chirp for at least two weeks first.
- Button to test the call path.

**Power.** Two AA alkaline cells, one year. That allows roughly 0.2 mA average for everything, the output included. An ordinary relay held energised takes over a hundred times that.

**Constraints**
- No firmware; hospital engineers must be able to follow the schematic.
- Static from bedding lands on the switch plug. It must not silence the box.
- Box is wiped with disinfectant and hangs on the bed rail. Under 100 x 60 mm, cells included, 25 mm deep.

**Out of scope.** Wireless, logging, medical certification. Detecting the box being unplugged from the wall is the call system's job.
