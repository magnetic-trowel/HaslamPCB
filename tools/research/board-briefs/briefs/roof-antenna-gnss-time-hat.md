# GNSS time HAT with a roof antenna that can short out

For a final-year project I'm turning a Raspberry Pi 4 or 5 into the time server for a shared house and its small rack of machines. I need the HAT: a GNSS timing receiver, a pulse-per-second signal into a GPIO, and an SMA socket for an antenna on the roof.

The receiver should be a module that can hold a fixed position and time from it, with its pulse good to 100 ns or better. The Pi's own interrupt handling will add microseconds after that, which I accept. Data goes over the header's serial pins; I'll give up the serial console there.

The antenna is an amplified type with 28 dB of gain, fed its power up the coax: 5 V, normally 10 to 30 mA, through 10 m of cable. The cable runs through a sash window, and sooner or later somebody will crush it. A dead short, for weeks, must not reboot the Pi, damage anything or get the board too hot to touch, and it should recover by itself when the cable is replaced. I want software to tell three cases apart: open, normal and shorted. An antenna drawing only 8 mA isn't open.

That feed joins the same line as the satellite signal, which is around -130 dBm at the antenna and still only about -110 dBm when it reaches the board. The supply mustn't load it or put noise on it, and directly underneath is a computer with USB 3 and a switching regulator. The socket also has to take static from a roof cable. A proper lightning arrestor goes outside and isn't your job.

A replaceable coin cell keeps the receiver's clock and satellite data alive, so that it is back quickly after a power cut. The Pi is on nearly all the time, so I'd expect the cell to last five years.

Please follow the HAT+ rules, including the ID memory and the state where a halted Pi leaves 5 V on but turns 3.3 V off. The SMA goes on an edge where a cable doesn't block the USB, Ethernet or power sockets, and the Pi 5's cooler has to fit underneath.
