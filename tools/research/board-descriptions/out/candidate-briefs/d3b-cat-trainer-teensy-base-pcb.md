# PCBench: A Dataset for Printed Circuit Board Routing

Board `d3b-cat-trainer-teensy-base-pcb` from https://github.com/PCBench/PCBench at `dec3be75cbde`, file `PCBs/cat-trainer_teensy_base_pcb/processed.kicad_pcb`. Licence BSD-3-Clause (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/PCBench/PCBench/dec3be75cbdef74787625f9043c7391cd473bb64/README.md.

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

- 2 copper layers; outline 69.85 × 52.07 mm; 28 footprints, 27 nets.
- Corpus tags: 2layer, legacy-format.
- Parts: ICs: nRF24L01+, Teensy_3.2, LM7805CT, LD1117V33, TA8428K; also 1 resistors, 7 capacitors.
- Title block: title: Teensy Base PCB.
- Text on the board: Cat Trainer rev. 1a / nRF24L01.
