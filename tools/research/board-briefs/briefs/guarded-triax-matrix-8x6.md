# 8 x 6 guarded switch matrix for picoamp transistor testing

Interfaces first, since they decide most of this board.

- **Device side:** 8 three-lug triaxial leads from a probe station: signal, driven guard, and outer shell at chassis earth.
- **Instrument side:** 6 more of the same from a parameter analyser. Four are source-measure channels that drive their own guards at the signal's voltage. The other two usually carry ground and a pulse source.
- **Control:** USB to the lab PC, as a serial port with plain text commands.
- **Interlock:** a dry contact, closed while the probe-station lid is shut. Lid open means every crosspoint opens, without firmware being involved.
- **Supply:** 12 V DC desktop brick.

The analyser should run overnight, without anyone re-plugging cables, on arrays of thin-film transistors. Any device lead must be able to reach any instrument line, signal and guard together, under script control. Joining two leads to one line is normal. Never more than 12 of the 48 crosspoints are closed at once.

Limits:

| | |
|---|---|
| Signal and guard to chassis, or between any two lines | up to 200 V, either polarity |
| Current | 100 mA switched rating, though scripts switch with the sources at zero |
| Closed path, signal conductor | under 1 ohm |
| Error current added to one line with its neighbours 10 V away | under 1 pA, at 23 °C and below 50 % RH |
| Decay after a 100 V step | under 5 pA after 10 s, under 1 pA after a minute |

At 200 V I accept the leakage growing in proportion. The 1 pA covers the whole switchboard, including the seven open crosspoints hanging on the same line. That is 10 teraohm in total, while ordinary reed relays only promise about 1 teraohm across an open contact. Relay choice therefore needs real thought. Please show the leakage sum for the selected part. If the sum relies on typical rather than guaranteed insulation figures, tell me and I will have incoming relays screened.

The guard only helps where it lies between the signal and whatever sits at another potential. Plain circuit-board epoxy also soaks up charge and gives it back for minutes, which is what my settling numbers are about. The guards themselves are not safe low-voltage nodes: they sit at up to 200 V and need to be spaced and enclosed accordingly.

Coils are the other neighbour. A dozen energised relays put a couple of watts among the crosspoints, and leakage rises with temperature. Neither the coil drive, the processor nor the idle USB link may show up in a reading. At power-up, on a USB dropout or after a firmware crash the matrix must go to all-open. I also want the board to refuse a command that would tie two of the source channels together unless it carries an explicit override.

It goes in a 2U rack tray. The board can be up to 350 x 250 mm, with device triaxes on the front panel and instrument triaxes on the rear. Panel-mounted jacks with short internal leads are fine if you prefer them to board-mounted ones. We solder and clean through-hole relays ourselves, so say what cleaning the finished board needs. Relay type, drive scheme, microcontroller and layer count are yours. Measuring functions are out of scope: the analyser does all of that.
