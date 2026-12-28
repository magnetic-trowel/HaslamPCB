# Replacement drive for tuning-fork watches built for mercury cells

Watches from the 1960s driven by a humming 360 Hz tuning fork were made for 1.35 V mercury cells, and they are our restoration shop's worst comebacks. On 1.55 V silver oxide cells the fork swings too far, the index wheel skips teeth, and the watch races.

I want a tiny board to replace the original transistor, resistor and capacitor, drive the original coils, and keep the fork swinging as it did on 1.35 V.

- **Connections:** cell, drive coil pair and sense coil, on pads for hair-fine wire. Expect roughly 15 kΩ for the drive pair and 0.2 V peak from the sense coil.
- **Cell:** silver oxide, 1.6 V fresh to 1.45 V nearly spent, with fork swing steady within 5 %.
- **Life:** a year on 70 mAh, so 8 µA average including about 6 for the fork.
- **Starting:** within a few seconds, without tapping the case.

The coils are irreplaceable. A backwards cell or a jammed fork must not leave current flowing steadily through them.

The sense signal runs millimetres from the drive. If one leaks into the other, the push is mistimed and the watch gains or loses.

Aim for 10 x 4 x 1.8 mm with parts, bare side insulated from the brass plate. No microcontroller or quartz: the fork keeps the time. We set the swing once, on the bench.
