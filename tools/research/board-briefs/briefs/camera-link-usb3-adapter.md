# Camera Link to USB 3 box for older microscope cameras

Good microscope cameras are being scrapped because their Camera Link frame grabber card won't go into any new PC. Half the labs I visit for repairs have one tied to a dying computer. I want a pocket box: camera cable in one end, USB-C out the other, done.

It has to take any Base camera (one cable, 26-pin MDR socket with jackscrews) up to the full 85 MHz pixel clock over a 5 m cable. That is four data pairs and a clock pair at 595 Mb/s each, 255 MB/s of picture. The camera's serial port and all four of its control lines have to work too, driven from the PC. USB must run at 5 Gb/s, with the plug either way up.

PCs stall now and then. The box should ride out a 100 ms pause at full rate without losing a line. My programmer would like an FPGA with free tools, a programming header and updates over USB.

Power comes from the USB port. Some newer cameras also take their power up the camera cable, 12 V at up to 4 W. Two things there:

- On an ordinary camera those same two wires are ground. The box must work out what is plugged in before it puts 12 V on them, cut off if the camera is unplugged or shorts, and stay off when unsure.
- Box and camera together want more than a basic USB 3 port gives. Only offer camera power when the port says it can supply 3 A. Otherwise run the box alone and show it on a light.

These cables get plugged in live, by people in socks on lab carpet, and the camera is often earthed through a different outlet from the PC. A zap or a bit of ground difference shouldn't kill the receiver, but whatever protects those fast pairs mustn't smear them: one bit lasts 1.7 ns, and all five pairs have to stay in step.

It will sit in a closed aluminium case with no fan, about the size of a deck of cards, in rooms up to 35 °C. Camera socket on one short end, USB on the other. Two-cable cameras are out of scope.
