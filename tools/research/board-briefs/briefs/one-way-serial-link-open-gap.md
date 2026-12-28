# One-way serial link with a visible gap

Interfaces and limits first, then the reasons.

| Side | Port | Requirement |
|---|---|---|
| Sending (plant) | RS-422 in | one pair and ground, up to 100 m, screw terminals |
| Sending (plant) | RS-232 in | female DB9, wired as a modem (DCE), up to 3 m |
| Sending (plant) | Power | 18 to 32 V DC, under 1.5 W |
| Receiving (office) | RS-232 out | same connector and wiring, to a logger, up to 3 m |
| Receiving (office) | RS-422 out | one pair and ground, up to 100 m |
| Receiving (office) | Alarm | relay contact, 30 V DC, 0.5 A |
| Receiving (office) | Power | its own 18 to 32 V DC supply, under 2 W |

Any asynchronous format from 1200 baud to 921.6 kbaud must pass without configuration. One input is used at a time, chosen by a jumper or switch on the sending side. Both outputs are always live.

The job: a utility has a protection controller that prints readings out of a serial port. The office wants those readings in a logger. The security people will allow it only if nothing on the office side can ever influence the controller, and they do not accept "the software doesn't do that" or "that pin isn't used". They want to see that no return path exists.

So this is one board with two electrically separate halves, and the guarantee is the shape of it. A bare strip at least 12 mm wide runs right across, with no copper on any layer and nothing spanning it except the optical path. The only thing that crosses is light, along a single path, from one emitter on the sending half to one detector on the receiving half. An ordinary optocoupler or isolator chip straddling the strip is not acceptable, however good its rating, because an inspector cannot see inside it. Plastic fibre, a light pipe or open air are all fine. No emitter of any kind should face the sending half's optics from the office side, and that includes indicator LEDs. The two halves share no supply, ground, chassis metal or mounting hardware that conducts. Their grounds belong to different buildings, and the gap must hold 2.5 kV RMS for one minute.

The same thinking applies at the plant connector. The controller's receive-data pin must go nowhere at all. If its RS-232 port insists on seeing handshake lines before it will talk, those have to be satisfied on the sending half with steady levels, selectable by jumper, and never by anything derived from the far side. The logger's port gets the same treatment on its own half, and its transmit pin is also left unconnected.

Now the timing. At 921.6 kbaud one bit lasts 1.09 µs. Nobody can ask for a repeat, so I want the whole board, input connector to output connector, to stretch or shrink a pulse by no more than 150 ns between the RS-422 ports, or 250 ns where RS-232 is involved. Optical parts turn on and off at different speeds, and that shifts with temperature and received light. Delay itself does not matter. Nothing with firmware should be needed anywhere on the board.

The other weakness of a one-way link is that silence is ambiguous. The office side needs to tell two cases apart and show each on its own LED:

- Light path lost: the sending half has no power, or the optical path is blocked or broken. A quiet sender and a dead one must look different.
- No data: the light is healthy but nothing has arrived for a while. The controller sends a record every second, so a timeout of about 10 s is right.

Either case drops the alarm relay, and so does losing office-side power. An unplugged input cable should settle to a quiet idle line, not to a stream of garbage characters. On the sending half I want a power LED and one that shows traffic coming in.

It will live in a substation relay room, -20 to 60 °C, on DIN rail in a plastic case with a clear lid so that the gap stays visible. That lid lets in LED room lighting, a torch and sometimes low sun, and none of these may corrupt data or be taken for a healthy sender. There is switchgear in the room. The supplies carry contactor spikes, and the 100 m cables see surges and static, so every terminal needs protection suited to that.

The case takes a board up to 120 x 80 mm. Plant connections go on one short end and office connections on the other, with the gap in between and lettering that shows which way the light travels.

We will build about forty, so please use ordinary parts with years of supply left. Two layers should be plenty. Hand soldering the optical pieces is acceptable. The optical method, the supplies and the way lost light is detected are your choice.
