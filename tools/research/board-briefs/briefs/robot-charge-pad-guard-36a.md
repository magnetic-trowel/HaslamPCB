# Charge-pad guard for a mobile robot, 33.6 V at 36 A

Hi,

Our robot drives up to a dock and charges through two bare spring contacts on its flank. Today only a fuse separates those contacts from the battery, so they are live whenever the robot is out on the floor. I want a solid-state switch in between.

**The setup**

The pack is lithium-ion, 8 series and 18 parallel, 33.6 V full and about 24 V when we normally dock. Two Mean Well NPB-1700-24 chargers in parallel at the dock are set to give 36 A in total, for well over an hour. They put out their voltage without needing to see a battery first. Next year may bring 45 A.

**What it should do**

- Keep the pads dead (under 1 mA into anything touching them) until a real charger is there and the contacts have settled, then connect without a current spike. A few microamps leaking through your own switch must not look like a charger.
- Let current flow only towards the battery, and go dead again when the robot leaves, even at zero current with a full pack. Once connected, the battery itself holds the pads up, so "voltage present" proves nothing.
- Start with a pack so flat that its protection has disconnected and shows 0 V.
- Accept a 12 V inhibit signal from our main board and return an open-drain "charging" signal.

**The nasty case**

Someone drops a wrench across the pads while it is charging. The pack can deliver over 1 kA, limited at first only by a microhenry or two of cable, so current climbs by more than 10 A every microsecond. The board has to open by itself and survive the kick when it lets go. We have a fast DC fuse at the pack for the day your switch has failed short; the board must stay in one piece until that blows.

**Practical things**

The sealed bay reaches 45 °C, with an aluminium wall to bolt to. Please stay under 6 W at 36 A. Heavy cables on bolted lugs, pads one end, battery the other. Idle drain from the pack below 100 µA.

No microcontroller unless you see a good reason. The rest is up to you.

Thanks!
