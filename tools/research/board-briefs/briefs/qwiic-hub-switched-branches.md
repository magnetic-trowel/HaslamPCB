# Qwiic hub that can cut off a misbehaving sensor

Anyone who has left a string of I2C sensors running for months knows the failure: one of them locks up holding the data line low, and every other sensor on the bus vanishes with it. The usual cure is a person pulling a plug. I want a small hub that lets the host do that remotely.

One Qwiic socket goes to the host and five go out to branches. By I2C command the host can connect or disconnect each branch's bus and, separately, switch its 3.3 V on and off. It should also be able to read back which branches have tripped. An LED per branch shows power. Everything is 3.3 V at up to 400 kHz, and I want to put two hubs on one host, so the address must be changeable.

Each branch may take 200 mA. Five of those make 1 A, and a Qwiic cable is conservatively good for about 226 mA, so branch power comes from a USB-C socket on the hub, fed by an ordinary 5 V charger. A shorted branch, or a sensor plugged in live, must not disturb the other four or reset the hub.

Three things have caught me out before:

- A sensor with its supply switched off can stay half alive on current arriving through the clock and data lines, and then it never really resets. Off has to mean below about 0.3 V at the socket.
- If the branch that hangs is the one currently connected, the host cannot talk to the hub to disconnect it. The hub has to notice and let go on its own. Some sensors legitimately hold the clock for 150 ms, so half a second is soon enough.
- Host and hub are powered separately. Neither may feed the other when only one is on.

Put the host and USB sockets on one edge and the branches where five cables can be plugged in without a fight, with mounting holes and readable labels. Two layers. Whether this takes a small microcontroller or just a few logic chips is up to you; if there is firmware, give me a way to load it.
