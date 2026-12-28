# Four-beam 2.45 GHz antenna, all copper, pick a port to pick a beam

Can you draw me this? I want a flat antenna for the shed window with four coax sockets. Plug the Wi-Fi radio into one and the beam points about 15 degrees left; another gives 15 right, the other two about 45 either side. No switches, no power, no chips: four printed patches in a row, fed through a printed Butler matrix. I'll also use it to show my radio club how phase steers a beam.

What I'm hoping for, 2.40 to 2.4835 GHz, 50 ohms:

- 10 dB return loss or better at every socket
- 10 dB or better between any two sockets
- 5 dBi real gain on the two inner beams, losses included
- beams within 5 degrees of where they should be

Watch the second one. If the patches are off tune their reflections come out of a *different* socket, so the one I'm measuring looks perfect.

I'd like ordinary FR-4, but it's lossy and its dielectric constant is only roughly known, and there's nothing to trim afterwards, so tell me how far it can drift before the beams smear. The box takes a board up to 280 x 200 mm. SMA sockets along one long edge, labelled by beam direction, and mounting holes that don't upset anything. Transmit power is 100 mW at most.
