# Tabletop dock for bare JAMMA arcade boards

I want to run original arcade boards on a table with a TV, without a cabinet. The game plugs straight into this dock.

**Connections**
- Game: 56-way, 3.96 mm pitch JAMMA edge socket, with the key fitted.
- Input: 24 V, 5 A brick on a locking connector.
- Players: two DB15 sockets wired for Neo Geo style controllers. Inputs are active low with pull-ups on the game board.
- Buttons for coin, service and test on the dock.
- Picture: SCART socket, RGB with composite sync. Sound: stereo RCA carrying the same mono signal.

**Power for the game**
- 5 V at up to 8 A, 12 V at 1.5 A, -5 V at 0.3 A.
- The 5 V must measure 4.9 to 5.1 V on the game board, not on the dock. Below about 4.8 V these boards glitch or reset. Turning the supply up to hide the drop slowly kills irreplaceable chips.
- The socket has only four 5 V contacts, good for about 3 A each, and they age. If whatever you use to sense the voltage goes open or dirty, the output must still stay below 5.25 V. On a real fault it should shut off before 5.5 V.
- A shorted game should trip the supply cleanly.

**Video and sound**
- Game RGB varies from about 1 V to nearly 5 V peak. The TV wants 0.7 V into 75 ohms, so I need one level control that keeps the colours matched. Sync arrives as 5 V logic and has to leave at a safe 75 ohm level.
- The speaker output is already amplified, several watts, and often bridged. Neither side may be grounded. Bring it down to about 1 V rms with a volume knob.

Eight amps of digital return current share this board with the picture and sound. On my lash-up you could see it as faint bars and hear it as buzz.

**Awkward games**
- Contacts 25, 26, c and d are unused or extra buttons, depending on the game. Make them selectable per player.

Sockets for the TV and brick go at the back, players in front, and the game stands off one side. Topology and board size are yours.
