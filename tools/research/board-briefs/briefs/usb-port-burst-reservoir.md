# Reservoir box so a small USB port can run a receipt printer

My little 5 V thermal printer idles at 100 mA, then wants 2 A for a second while it prints. The port on the till computer is good for 500 mA. Plugged in directly, the printer browns out halfway through a line or the port shuts down. A second wall adapter works, but there is no spare outlet at the counter.

So I'd like a small in-line box that sips from the port, keeps energy in two supercapacitors and delivers the burst itself. No battery, because it will be plugged in for years and forgotten. I have 10 F, 2.7 V cells in mind, but do check my choice.

What it should do:

- **Input:** USB-A plug on a short lead. Expect 4.4 to 5.25 V at the board. Never draw more than 450 mA, even while the capacitors are completely empty. Plugging in should be no harder on the port than any ordinary USB device.
- **Output:** USB-A socket, 4.75 to 5.25 V, up to 2 A for one second, every 15 seconds. Now and then there are two bursts back to back.
- **Data:** the printer is a 12 Mbit/s USB device, so its data pair passes through.
- **First start:** leave the output off until there is enough stored for a full burst, then light a green LED. A minute or so is fine.
- **Unplugging:** the output goes off within a second, and nothing flows back into the computer. A shorted output must not hurt anything either.

The awkward part is that the capacitors sag as they empty, so the current out of them is highest just when their voltage is lowest, and their internal resistance takes another bite. The two cells won't be identical, and neither may be pushed past its rating over years of sitting full.

I'd like it no bigger than a matchbox, though the capacitors may decide that. Two layers, no firmware if it can be avoided.
