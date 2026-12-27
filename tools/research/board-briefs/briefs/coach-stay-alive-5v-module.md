# Stay-alive 5 V module for model railway coaches

Need: one module per coach that turns whatever is on the rails into steady 5 V for an LED strip and a small sound module, even over dirty track.

**Input.** Two wires from the wheels. Plain DC, either way round, or DCC: a square wave that reverses polarity every 58 µs or so. 8 to 22 V in use, surviving 27 V. Contact breaks and remakes many times a second.

**Output.** 5 V ±5 %, 150 mA continuous. No dip that restarts the sound module.

**Ride-through.** Half a second at full load with no track power, once charged. That has to hold at 8 V on the rails as well as at 22 V. Output comes up straight away on an empty reservoir; filling it from flat may take a minute.

**Inrush.** Twenty coaches share one 15 V, 3 A booster, and after a short clears they all refill together. Bought modules look like a dead short and trip it again. Limit: 50 mA per coach on top of what its load is using, whatever state the reservoir is in. A spike under a millisecond is fine.

**DCC signal.** Locomotives read their commands from those edges. Don't round them off.

**Size.** 14 mm wide, 45 mm long, 10 mm tall including parts. Taped inside a closed plastic coach, so it can't run hot. Solder pads, no connectors.

Two layers. Building thirty.
