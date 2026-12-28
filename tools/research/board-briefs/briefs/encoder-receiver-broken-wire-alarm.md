# Encoder receiver that notices a broken wire

Last month a gantry axis ran flat out into its end stop because one encoder wire had cracked inside the drag chain. The receiver chip saw an open input, put out a steady level as designed, and the controller believed the motor wasn't moving. I want a board between the encoders and the controller that catches this.

There are two incremental encoders, each on 10 m of shielded cable. Each sends A, B and Z as 5 V differential pairs (RS-422 style, at least 2 V between the wires when healthy), up to 300 kHz per channel. The controller wants six plain 3.3 V signals over 20 cm of ribbon.

The board gets 24 V from the cabinet and powers both encoders: 5 V, up to 150 mA each. They need at least 4.75 V at their own end. The supply cores are 0.25 mm², so work out what gets lost on the way. A short in one encoder cable should not take down the other encoder or the board.

What counts as a fault: any single core open, either wire of a pair shorted to the other, lost encoder supply, or the plug pulled out. It has to be caught with the machine standing still, since Z sits at one level nearly all the time. It also must not cry wolf when a good signal passes through zero on every edge. Within 1 ms is quick enough.

On a fault, a red lamp for that encoder comes on and stays on until someone presses reset, because cracked wires come and go as the chain moves. One shared output goes low and stops the axis. The controller input has a 10 k pull-down, so high means healthy, and a dead or unplugged board must read as a fault too.

The cables run beside the motor leads from two inverter drives, so expect noise common to both wires of a pair. Some machines have only one encoder; I need a way to switch the second channel off that can be seen at a glance.

Pluggable screw terminals on the field side, DIN rail or four screws. No microcontroller if you can avoid it. This is not the emergency stop; that is wired separately.
