# Remote-console card on a low-profile slot bracket

When a server with no management controller hangs before the operating system loads, somebody gets in a car. About half of our sixty small servers are like that, in rooms nobody wants to drive to. I want a card that gives me the screen, keyboard, a bootable virtual disk and the power button over the network, without another box and four cables behind each machine.

It must stay up when the server is off, crashed or unplugged. Main power is PoE from the management switch, ordinary 802.3af. A USB-C socket on the bracket takes a 5 V supply where there is no PoE. Both may be connected at once. I'd like the card to stay under 5 W. Don't try to run it from the slot: the standby pin there is only good for 375 mA, and I want no electrical dependence on the host.

**On the bracket:** HDMI in, fed by a short cable from the graphics output; RJ45, 100 Mbit is plenty; the USB-C power socket; one status LED.

**Inside the case:** a USB 2.0 high-speed device connection to a motherboard header over about 40 cm of cable, and a front-panel connection that presses power and reset and reads the power and disk LEDs. The case's own buttons and LEDs must keep working. Those headers often get wired backwards.

The processor runs Linux. Capture has to accept 1080p60, because that is what the BIOS screens come up in, though 30 frames per second of H.264 to the browser is enough. HDMI receiver chips go in and out of stock; choose one that can actually be bought, and I will supply it separately if the assembler can't. Disk images live on a removable microSD card. The server must see a monitor attached even while the card is still booting, or some graphics outputs stay off.

What killed our trial with an off-the-shelf unit was back-feeding. With the server unplugged and the KVM alive, current leaked in through the video and USB cables. Standby LEDs glowed, and two boards refused to cold start until we pulled the HDMI lead. Cutting the 5 V pins in both cables did not cure it. I want this checked for every conductor going to the host, in each combination of host on or off and card on or off. No host supply rail may be lifted above 0.3 V. The reverse counts too: a live host must not half-power a dead card and leave its capture chip hung.

The power button output deserves the same suspicion. A card that is booting, crashing, being updated or losing power must never press it.

PoE brings in a long cable from another cabinet, while everything else on the card shares the server's ground, so that supply has to be isolated. Expect static on every bracket connector.

It has to fit a standard low-profile card and take either height of bracket, in one slot width, with nothing tall enough to touch the neighbouring card. The air there can reach 50 °C.

Security: a physical jumper that blocks writes to the boot firmware, and a serial console on an internal header. No microphone, no wireless, nothing on the board that I would have to explain to an auditor.

Processor, memory, HDMI receiver and storage for the operating system are your choice. Audio, HDMI pass-through and gigabit are not needed.
