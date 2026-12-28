# PCIe card that keeps two M.2 drives alive after the power dies

In our cheap student-built NAS, two consumer NVMe drives act as a mirrored write log. When the mains fails they lose whatever is still in their internal cache, so the card must keep them running while they empty it. We have five weeks and about 80 euros per card, drives not included.

Low-profile, single-slot card, x8 edge connector, both drives 2280. The motherboard splits the slot into two x4 links but supplies only one reference clock. PCIe Gen 3 speed.

Drives take 3.3 V only, within 5 %, and each can jump from idle to 8 W in microseconds. After the slot's 12 V collapses, supply both at 8 W for half a second, then 3 W total for ten more seconds. The slot allows us 25 W in all, including recharging, and protection must be ready two minutes after power-up.

Warn drives that have a power-loss pin straight away. Many ignore it, so we won't promise lossless storage.

The worry: a dying host asserts reset, and a drive reset at that moment stops saving; yet ordinary reboots must reset the drives normally. And no stored energy may leak back into the dead motherboard, through any pin.

Show charging, ready and worn-out storage on LEDs. The case reaches 50 °C and should run five years. Storage type, voltage and converters are your call.
