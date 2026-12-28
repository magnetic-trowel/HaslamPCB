# Modem that talks through a mooring wire

A dozen home-built loggers hang down one plastic-jacketed steel wire, up to 1 km long, under our sailing club's buoy. I want live readings without drilling a housing. Each logger clamps a split ferrite ring round the wire. The wire and the seawater make a single-turn loop, so every ring hears every other.

I need the board inside each logger; the buoy end will use the same one, so define the wake-up tone yourself. The ring's 100-turn winding both sends and receives. Its inductance lands between 30 and 60 mH depending on how the halves close, and I can't trim it once sealed. I'd copy the commercial scheme: 4.8 kHz carrier, phase flips for data, 1200 baud, one talker at a time.

I guess the weakest signal is about 50 µV across the winding, and the same winding sees around 10 V when we transmit. It must be listening again within 20 ms.

Power is three alkaline D cells, 2.7 to 4.8 V, for a year in cold water. The modem gets 4 Ah of that. It sends 200 bytes every ten minutes when called, otherwise listens for a wake-up tone on 50 µA or less. Eleven neighbours chatting mustn't keep it awake.

The logger side is a 3.3 V serial port plus a wake line, and it switches a noisy supply on unannounced. Board: 100 x 40 mm, for a tube.
