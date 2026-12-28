# Ceiling microphone and chime node on an A2B pair, for converted minibuses

Drivers of our converted school and patient-transport minibuses need to talk with passengers hands-free, without us pulling screened microphone cable through the roof. The plan is a chain of small round units in the headlining, joined by one twisted pair that carries both audio and power. A head unit we already own runs the bus. This request covers the ceiling node: one design, fitted three times per vehicle.

**The bus**

It is Analog Devices A2B, and we would like the AD2428 family because the head unit and its software are built around it. The node is set up entirely over the bus, so it needs no microcontroller. The pair is unshielded, up to 10 m from one unit to the next and 30 m in all.

Each node has one connector towards the head unit and one towards the next node. If the cable beyond a node is cut or shorted, that node and those before it must keep working; a short interruption is acceptable.

**Power**

Everything comes from the pair. The head unit supplies 8 V and folds back at 300 mA, and that has to cover all three nodes and the losses in the cable, start-up included.

**Microphones**

Four digital microphones listen down through the headlining grille, spread around the unit so that the head unit can steer towards a seat. That only works if all four are sampled together. They should be good enough for clear speech from a seated passenger over road noise. The lower face of the board lies almost against the grille foam, so the parts have to be on the upper side.

**Speaker**

Each node drives one 8 ohm, 40 mm speaker on a short loose lead. It plays door and stop-request chimes, and short talkback words, which can be as quiet as the power budget dictates. The loudest chime starts at 1 W and dies away in about 400 ms, at most once every 5 seconds, and all three nodes may chime together. That is more than a node's share of the bus. How you bridge the gap is up to you, provided every chime sounds the same and the node does not upset the bus when the chain first powers up, one node after another. There should be no thump at power-up or when the link is lost.

**What went wrong on the bench**

Our trial used an evaluation board with an amplifier hung off its supply. Every chime pulled the bus voltage down, the two nodes further along dropped out, and the whole chain had to be rediscovered, which takes the microphones away just as somebody is asking for the bus to stop. We also heard the amplifier's switching as a faint whine in the microphones.

The other worry is radio. The same two wires carry fast data and the supply for this node and every node beyond it. If the board loads one wire differently from the other, 30 m of unshielded cable becomes an antenna running past the FM and DAB aerials in the same roof. We will take a sample to a pre-compliance lab, with vehicle emission limits (CISPR 25) as the aim, and want to be able to adjust the bus filtering there without a new board.

**Life in a vehicle**

- -30 to +85 °C behind the headlining, with condensation in winter.
- During fitting or a later repair, either bus wire may touch chassis or the vehicle battery, up to 16 V. The link may drop while that lasts, but nothing may be damaged.
- Installers handle the connectors without any static precautions.

**Fit**

- The unit replaces an existing dome light: round, 90 mm across at most, with three M3 fixings near the rim and 13 mm of height above the board.
- The bus connectors must latch, and an installer working overhead must not be able to mix up the two directions or plug the speaker into the bus.

**Left to you**

Microphones, amplifier, how the supplies are made, connectors and layer count. A small status light that the head unit can switch would help during fitting, and we would like to reach the node's I2C lines for debugging. The housing, speaker, head unit and audio processing are not part of this job.
