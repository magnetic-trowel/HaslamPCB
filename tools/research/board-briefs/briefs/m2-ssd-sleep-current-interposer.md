# M.2 interposer that measures an SSD's supply current without slowing it down

NVMe drives are supposed to sleep on almost nothing, and I need to see what they really draw. This board sits between the laptop's M-key slot and the drive and records the current on the drive's 3.3 V supply.

One end is itself an M.2 M-key module edge. The other end, outside the opened laptop, has a socket and screw post for a 2280 drive. The first 90 mm, inside the laptop, must stay 22 mm wide; beyond that it may widen. All four PCIe lanes, the reference clock and every sideband signal pass through. The link should still train at 16 GT/s and run for an hour without uncorrectable errors.

Deep sleep is about 50 µA, and I want that within 5 %. Bursts reach 3 A and start within microseconds. I'd like 100,000 current readings a second with no gaps, plus supply voltage at a slower rate, sent over full-speed USB to a second computer that also powers the electronics.

The drive must not notice the measurement. The board may lose at most 60 mV at 3 A, and a sudden wake must not dip the supply by more than 100 mV.

The two computers' grounds will meet at this board. Current returning through the USB cable must neither corrupt the reading nor disturb the link.

I change drives weekly, and M.2 sockets are rated for only about 60 insertions.
