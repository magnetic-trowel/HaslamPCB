# Solid-state replacement for ST-506 hard drives in plant controllers

Four 5.25 inch MFM hard drives failed on us last year, and each one cost a shift. They have the ST-506/ST-412 interface, and eleven plant controllers from the mid-1980s boot from one or two apiece. I need a board that goes in the drive's place and holds the disk image on microSD. The same board must also read a surviving drive on the bench to make that image.

**In the machine**

- The host's existing cables plug on: a 34-way control cable shared by both drives, one 20-way data cable per drive, and the usual 4-pin drive power plug. The original drives have card-edge contacts, and ours must take the same cable ends.
- One board stands in for one drive or both, drive number set by jumpers. It may share the control cable with a real drive, so its termination must be removable.
- Control lines are 5 V, active low, open-collector. Each input is terminated 220 ohm up, 330 ohm down at the last drive, and drives are specified to sink 48 mA. Cables run up to 3 m past contactors.
- Read and write data are differential pairs at 5 Mbit/s. A bit cell is 200 ns, and the information is in where each pulse falls, so I want playback and capture good to 5 ns.
- The host can change heads in microseconds and expects data straight away. A full cylinder of up to 16 heads has to be in memory for each drive, about 340 kB of raw bits.

**Power and shutdown**

Operators turn these machines off at the isolator. Nothing warns the drive. A memory card caught in mid-write may not survive that. The board has to notice 12 V or 5 V going away, stop accepting writes, finish saving what it holds and close the card. I want 5 seconds of running after the rails go, from stored energy, at end of life and at 50 °C.

During those seconds it must not feed the dead host through any pin of any cable. Half-powering 40-year-old logic is how I lose a controller.

Stay below 1 A on each rail, including while the reserve charges; that is less than the old drives drew. They typically took 18 seconds to report ready, so use that time, and don't report ready until there is enough stored to shut down safely. If power flickers off and returns, the board must restart by itself every time.

**On the bench**

Connected to a real drive that has its own power supply, the board acts as the controller: it selects, steps, and records the raw transitions. A physical switch or jumper must make writing to that drive impossible, whatever the software does and while power is coming up. Images come off on the card or over USB, and the USB cable must not power the host or the drive.

**Fit and service**

It mounts in a half-height 5.25 inch bay using the drive's bottom screw holes, with connectors at the rear where the drive had them and the card reachable from the front. Ready, activity, reserve-charged and fault lights go there too. Avoid storage parts that will need replacing within ten years at 50 °C.

Processor or FPGA is your choice, as long as the tools are free. RLL drives, 8 inch drives and networking are out of scope.
