# USB hub that can really unplug eight student boards

My embedded systems students work from home and their boards sit in a rack in our lab. Eight boards share one PC. Every week somebody flashes code that hangs the chip, and I walk down two floors to pull a cable. I want a USB 2.0 hub that pulls it for me.

Shop-bought hubs that claim per-port power control mostly drop the data and leave 5 V on; the better ones cut the 5 V but leave D+ and D- connected. A small microcontroller stays half alive on current sneaking in through its data pins and never gets a proper power-on reset. So "off" on this hub has to mean that 5 V, D+ and D- are all disconnected and the 5 V at the socket is actively pulled down. With 1000 µF on the student's board I'd like it below 0.5 V in 300 ms.

It should appear to the PC as an ordinary hub with standard per-port power switching, because the open-source command line tool we use already speaks that. That command must do the whole disconnect.

**Ports**
- One USB-B upstream to the PC, high speed, through a 2 m cable.
- Eight USB-A downstream, any mix of low, full and high speed. Cables up to 1 m.
- A 12 V, 5 A desktop brick on a barrel jack.

Each port should supply 900 mA continuously, all eight together, so about 36 W at 5 V. The voltage at the socket should stay above 4.75 V at that load. Nothing should be drawn from the PC, and nothing pushed back into it when the brick is on and the PC is off. Some projects have their own supply and feed 5 V backwards up the cable; that must not keep the rack alive or damage a port that is off.

Students short things. A dead short on one port, plugged in live or appearing later, must trip that port only, and be reported to the PC. The other seven have to carry on without a reset or a dropped connection. I'd test this first.

I also want to read the current of each port from the PC, several times a second, from a few milliamps to 1 A with about 2 % accuracy at the top end. The readings must come over the same single cable to the PC, and a crash in whatever does the measuring must not switch any port. I don't need Ethernet, a display or USB 3.

My worry is signal quality. Each 480 Mb/s pair goes through a disconnect switch, surge protection and a connector, and each adds a bit of capacitance or resistance. The eight sockets also have to be spread out so that fat plugs fit side by side, 20 mm apart or more, which makes some of the paths long. A flash programmer that drops off the bus once an hour is worse than no hub.

It sits on a shelf in a 19-inch rack, 1U high, with the student ports in a row at the front and the PC and power connections at the back. There is no fan. One light per port should show on, off or tripped, right by the socket.

How you split the eight ports over hub chips, which switches you use and how you make the 5 V are your decisions. Please choose easily bought parts.
