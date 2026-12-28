# Push-to-talk voice bonnet for the Pi Zero 2 W

My computing class builds a talking assistant each spring. Every pair of pupils gets a Raspberry Pi Zero 2 W, a small speaker and a printed case, and by the end of term the thing answers questions about the school timetable. The two-microphone boards we used to buy needed a driver from the maker's website. A system update broke the install, and I lost two lessons to compiling kernel modules with thirteen-year-olds. I'd like our own board, and it has to work with what already ships in Raspberry Pi OS: one line in the configuration file, then record and play.

**On the board**

- Two digital microphones, giving a stereo recording. The pupils talk from about half a metre away and compare the two channels as an exercise, so put them as far apart as the board sensibly allows.
- A mono amplifier for a 4 ohm speaker, about 2.5 W at the loudest. The speaker has a short two-wire lead and I'd like a small plug that can't go in backwards.
- A big talk button, readable by the Pi.
- A slide switch that mutes the microphones by removing their power, so that no program can turn them back on. A red light shows when they are off, and it must follow the switch and not the software. With the mics muted, the Pi must still be able to play sound.
- One extra light the pupils can control.

Recording and playback share the Pi's single digital audio port, so everything has to run from the same clocks. Please check that the standard driver you choose can record as well as play, and tell me which one it is. If it insists on a particular pin, use that pin.

**Fit**

Pi Zero outline, 65 x 30 mm with the same four holes, sitting on the 40-pin header with the parts facing up. The memory card, the USB sockets and the HDMI socket have to stay usable. The case lid is 2 mm thick, and since we print it I can set its height to suit the board. The microphones must hear through small holes in it, and not the speaker rattling around inside. Tell me how high to set the lid, where to put the holes and what foam ring to cut.

**Power**

Everything runs from the Pi's 5 V pins. The Pi has a 2.5 A plug-in supply on a cable that isn't always a good one. At full volume the amplifier can pull over an amp in gulps, just when the Pi is busy on Wi-Fi. I don't want a loud answer to reboot the Pi or the next recording to have a buzz in it. The microphones are the delicate end of this board, and there are only 65 mm between them, the amplifier and the Pi's radio, whose antenna is directly underneath. Wi-Fi in our classroom is weak already, so please don't make it worse.

One more annoyance from the old boards was a loud pop from the speaker at switch-on and at the start of every sentence. I'd like that gone as far as hardware can manage.

**Making it**

I need thirty a year, assembled apart from the header, which we solder in class. The amplifier and microphone types are up to you, provided that the driver question is settled first. We only use push-to-talk, so it doesn't need to listen while it is speaking. No battery, no headphone socket.
