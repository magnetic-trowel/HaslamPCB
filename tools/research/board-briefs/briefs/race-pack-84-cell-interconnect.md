# Cell interconnect board for a 14s6p race battery segment

Our student electric race car lost two event days last season to its battery: once to a cracked nickel strip, once to a voltage sense wire that chafed and burned back into the loom. I want one circuit board to lie across the top of each segment, join the cells, fuse them, and carry the sensing out to our separate battery monitor.

**The segment.** 84 cells, size 21700, 4.5 Ah power type, in a plastic holder at 22.5 mm square pitch: 14 rows of six. Each row is one parallel group. All cells stand positive end up. We weld the positive cap and the negative shoulder of the can, a flat ring about 1.5 mm wide, from the same side, so a single board serves both. The two sit millimetres apart on every cell, and the can is live right up to that ring. The welder handles nickel or nickel-plated copper tabs up to 0.2 mm thick. The tab's joint to the board has to survive the weld heat, and the tab must flex a little, because cells and board will move against each other.

**Current.** 180 A for up to 10 s out of corners, 50 A RMS over a 25-minute run. Fully charged it is 58.8 V. The six cells in every group should share within 10 % as far as the board is concerned, including the end rows, where the current has to gather into bolted terminals, one at each end of the segment. Total loss in the board, links included, should stay under 10 W at 50 A.

**Cell fuses.** If one cell shorts internally, its five neighbours will push roughly 300 A into it. That cell's link must open within a second, while the neighbours' links, at about 60 A each, hold. The same links carry 30 A in every acceleration and must not age or nuisance-trip at 60 °C. A shorted pack is the main fuse's job. Board copper, a necked tab or a bought fuse: your decision, but show me why it opens where you say and doesn't leave a burning board behind.

**Sensing.** Fifteen voltage taps, each protected at the point where it leaves the power copper, so a chafed wire is a nuisance and not a fire. The monitor draws up to 200 mA through them when balancing. Temperature on at least 26 cells, spread evenly, using 10 k thermistors. The competition rules want the negative terminal measured, or the current path within 10 mm of it. The limit is 60 °C. A sensor sitting on warm copper reports the copper, and I want readings within 2 °C of the can at 50 A. The thermistor wiring goes to low-voltage inputs and will run beside metal at up to 58.8 V.

**Fit.** At most 350 x 150 mm, 12 mm clear above. Terminals at the two short ends, sensing connectors along one long side, latching, and impossible to swap or plug in reversed. The car shakes hard.

**Servicing.** People work on this with it live, because it cannot be switched off. I want as little bare metal as possible, clear group numbers and polarity marks, and somewhere to probe each group without a slip shorting two of them.

Use plain board copper if your sums support it, at a weight an ordinary board house offers. If they don't, tell me what you'd add.
