# Headphone guard: mute delay and DC trip

**Request:** small board, fitted inside homemade headphone amps, between the amp output and the jack. Stereo. No microcontroller.

**Reason:** a club member's amp failed with half its supply on one channel and burnt out a costly pair of headphones. Most also thump at switch-on. Speaker protectors don't help. They trip around 600 mV.

**Behaviour**

- Switch-on: headphones disconnected for 3 s, then connected.
- Supply lost: disconnected within 20 ms of the supply starting to collapse, before the amp starts to misbehave.
- Brief supply dip: same as supply lost. The full 3 s starts again.
- DC on either channel beyond about 70 mV, either polarity: disconnect. Wait for it to clear, then the full delay again.
- One LED: lit when connected.

**Speed of the DC trip:** 100 mV steady, within 1 s. Several volts, within 50 ms.

**Must not trip on:** 3 V RMS at 20 Hz. That is over 4 V of peak swing sitting on top of the 70 mV being looked for. Opposite offsets on left and right must not cancel.

**Supply:** the amp's own single DC input. 9 V in some builds, 24 V in others, same board, no links to set. A fixed "supply is low" threshold therefore won't do for the switch-off case. Budget 30 mA.

**Watch the reference.** In some of these amps headphone common is supply negative, after output capacitors. In others it is an artificial ground at about half the supply, made by a small op-amp. DC is measured against headphone common, wherever that is. The board must not push relay or logic current into it. That would shift the amp's ground and put a click in the ears each time the relay moves.

**Audio path:** headphones 16 to 300 ohm, up to 100 mA peak. Contacts must stay clean at microamp signal levels for years and still break a fault of 12 V into 16 ohm. Under 0.2 ohm added per channel.

**Mechanical:** 50 x 35 mm maximum, 15 mm tall, two mounting holes. Screw or crimp terminals for amp in, headphones out and supply. Builders wire it by hand, so it must survive a reversed supply.

**Open:** relay type, comparator arrangement, how switch-off is detected.
