# Replacement main board for an old puck-shaped smart speaker

Hi,

I have a drawer of retired puck speakers with good shells and drivers, and I want to run them from my own home automation server instead of somebody's cloud. The new board replaces the original completely and screws into the same shell. I have about ten to convert, so assembly by the board house matters more than the last dollar.

**What it should do**

Hear a wake word spoken normally from 4 m away in a living room, including while it is playing music, then stream the speech over Wi-Fi and play back the answer. Wake word and echo cancellation run on the board; the heavy speech recognition is on the server.

**Fixed by the shell**

I measured these from the original. Angles run clockwise seen from above, starting at the power jack.

| Item | Where |
|---|---|
| Board | 88 mm diameter disc |
| Screws | three M2.5, 36 mm from centre, at 60, 180 and 300° |
| Microphone holes in the lid | four, 32 mm from centre, at 45, 135, 225 and 315° |
| Buttons (up, down, action, mute) | 18 mm from centre, at 0, 90, 180 and 270° |
| Light ring | diffuser 41 mm from centre, lit from below |
| Power jack | 5.5 x 2.1 mm barrel, underside, facing out at 0° |

The lid is 3 mm above the board. Below there is 12 mm of room, except over the middle 45 mm circle, where the speaker magnet comes within 5 mm. The microphones must hear the room through the lid holes and not the inside of the box, so tell me what gasket to cut.

**Electronics I've settled on**

- ESP32-P4 as the main processor, because my audio code already runs on it. It has no radio, so it needs an Espressif companion for 2.4 GHz Wi-Fi. The shell is plastic.
- Four digital microphones, all sampled on the same clock.
- The original speaker: 4 ohm, 5 W, on a two-wire lead.
- Twelve RGB LEDs in the ring.

Power is the original style of adapter, 12 to 15 V at 1 A, centre positive. Loud bass, a Wi-Fi burst and a bright ring will coincide, and that mustn't cause a reset or a click. Idle and listening, I'd like it under 2 W, since it is on all year in a closed box.

**Mute**

The mute button must cut the microphones' power in hardware. Firmware can read the state but must have no way to override it. A red light shows when they are off, driven by the real state of that supply rather than by software.

**Where I expect trouble**

At full volume the microphones will see well over 100 dB from a speaker a few centimetres away, and the echo canceller has to subtract that. It can only do so with a faithful copy of what the speaker actually got, amplifier distortion included, in step with the microphone samples. A copy taken from the music file isn't good enough. My first prototype also had a whine in all four channels that followed the volume, so the class-D stage and its speaker lead deserve some thought.

There's no USB opening in the shell. A programming connector I can reach with the base off is fine. Amplifier, microphones, supplies and antenna are your call.
