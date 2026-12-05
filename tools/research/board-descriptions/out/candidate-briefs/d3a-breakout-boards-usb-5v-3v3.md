# PCBench: A Dataset for Printed Circuit Board Routing

Board `d3a-breakout-boards-usb-5v-3v3` from https://github.com/PCBench/PCBench at `dec3be75cbde`, file `PCBs/breakout-boards_usb-5v-3v3/processed.kicad_pcb`. Licence MIT (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/PCBench/PCBench/dec3be75cbdef74787625f9043c7391cd473bb64/README.md.

## Description (upstream)

PCBench is a dataset for PCB routing task, it includes a dataset consisting of 164 printed circuit boards (PCB), a data augmentation script to expand the dataset for supervised learning (SL) tasks, and a reinforcement learning (RL) environment.

PCB Routing Description Language (PCB-RDL):
We propose a JSON specification (final.json for each PCB design) called the PCB Routing Description Language (PCB-RDL) that expresses a PCB routing problem and its solutions intuitively using basic concepts in order to facilitate research into automated PCB routing using ML. Following figure shows is an example of PCB with marked components in PCB-RDL (Left) and it corrsponding PCB-RDL (Right).

Run:
The augmentation data can be generated with the script Scripts/Data_augmentation/augmentation.py. To generate 3 samples by randomly extracting 50% nets from the PCB 1Bitsy_1bitsy, please run the following command

Output:
All the generated PCBs will be stored in the folder named augmented_data under Scripts/Data_augmentation/. In augmented_data, all the generated samples will be stored in a subfolder with the name of selected PCB. Each generated sample has the name sample_index.json. For example, the above command will generate the following file under Scripts/Data_augmentation/

Installation:
The RL environment requires Python >= 3.7. You can simply install the environment with the following commands:

After installation, open a Python console and type

If no error occurs, you have successfully installed the PCB routing environment.

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 25.0 × 18.0 mm; 10 footprints, 8 nets.
- Corpus tags: 2layer, legacy-format.
- Parts: ICs: NCP1117ST33T3G; connectors: usb_plug [USB_A_THRU_HOLE], micro_usb_socket [micro_usb_b_smd_bottom_mount], 5V [Socket_Strip_Straight_2x02], 3.3V [Socket_Strip_Straight_2x02], GND [Socket_Strip_Straight_2x02], 5V [Socket_Strip_Straight_1x01], GND [Socket_Strip_Straight_1x01]; also 2 capacitors.
- Text on the board: usb-5v-3v3 (c) 2015 pp@myelin.nz.
