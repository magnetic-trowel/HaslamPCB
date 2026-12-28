# Pi Zero power board for 48 V golf carts

**Purpose.** Resort fleet, 40 carts. Each gets a Raspberry Pi Zero 2 W behind the dash, with a small display fed from the Pi's own USB port, showing a map. Need a board that sits on the Pi and powers it from the traction pack. Some carts have no 12 V at all, and the 60 V-rated converter modules we tried died at installation, most of them the moment they were plugged in.

**Input.** 48 V nominal lead-acid pack.
- 30 V with a tired pack climbing a hill, 59 V on charge, up to 65 V when equalising.
- Two fused wires about 2 m long, plus a thin third wire from the key switch: pack voltage when the key is on, open when off.
- Installers plug this into a live pack, often several times in a row, with a visible spark. The voltage at the connector then rings to well above the pack voltage. This is what killed the modules, so it is the main thing to get right.
- Someone will swap plus and minus. The board must survive that.

**Output.** 5.1 V into the Pi's header. About 1 A all day, 2 A for a few seconds when the Pi and display start together.

**Key.** Key on, power on. Key off, power off, at once. The Pi runs from a read-only card, so it needs no warning. With the key off the board may draw 1 mA from the pack at most, because carts stand all winter.

**Mechanical.** Pi Zero outline, 65 x 30 mm, same four holes, on the 40-pin header. The microSD card and HDMI stay reachable. We plug the Pi's own power socket, so nothing else ever feeds it. Pack and key wires leave from one short edge in a locking connector. Parts up to 15 mm tall are fine.

It lives in a small closed plastic box, where the air reaches 50 °C with the Pi running, and there is no metal to bolt to. At 1 A it has to run like that all day.

Pack negative is not connected to the cart frame. The board's negative may be the pack's, but the mounting screws must not touch it.

It uses no signals from the Pi and need not be a formal HAT, so no ID chip. Two layers please. The rest is up to you.
