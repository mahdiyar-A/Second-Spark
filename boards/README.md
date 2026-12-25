# Built-in boards

![The ESP32 board on the bench](../docs/img/workbench.webp)

Seven open hardware designs with circuit facts and fault lists checked by hand. The demos and the benchmark use these.

**These designs are not covered by the MIT licence of this project as a whole.** Each belongs to its designer, and its licence is in its own folder.

| Board | Folder | Parts | Designer | Licence | Source |
|---|---|---|---|---|---|
| USB-C power board | [`usbc-power`](usbc-power) | 8 | Hundaol Feyera Assefa | [MIT](usbc-power/LICENSE) | [`1e98523`](https://github.com/hundfeyr-web/usbc-breakout/tree/1e98523f83584bc7cd881afb0048587fa7ef3cc2) |
| STM32 mini controller | [`stm32-mini`](stm32-mini) | 28 | Micah Pinto | [MIT](stm32-mini/LICENSE) | [`139d8fc`](https://github.com/micahpinto/stm32-dev-board/tree/139d8fc1667e540645ded6077d1adb1aee275dfd) |
| ESP32 board | [`esp32-dev`](esp32-dev) | 29 | Hanqaqa | [CERN-OHL-P-2.0](esp32-dev/LICENSE) | [`53b14b6`](https://github.com/Hanqaqa/Easyduino/tree/53b14b66d64f25c55f88971c1c1b51656126bd30) |
| Nano-style board | [`arduino-nano`](arduino-nano) | 31 | Hanqaqa | [CERN-OHL-P-2.0](arduino-nano/LICENSE) | [`53b14b6`](https://github.com/Hanqaqa/Easyduino/tree/53b14b66d64f25c55f88971c1c1b51656126bd30) |
| STM32 bench controller | [`stm32-breakout`](stm32-breakout) | 33 | oxfordfish | [CERN-OHL-P-2.0](stm32-breakout/LICENSE) | [`2cbef88`](https://github.com/oxfordfish/stm32f103c8t6-breakout-board/tree/2cbef88a615851a7727c36f13659dbad1148afbb) |
| Uno-style board | [`arduino-uno`](arduino-uno) | 38 | Hanqaqa | [CERN-OHL-P-2.0](arduino-uno/LICENSE) | [`53b14b6`](https://github.com/Hanqaqa/Easyduino/tree/53b14b66d64f25c55f88971c1c1b51656126bd30) |
| RP2040 board, Pico style | [`rp2040-pico`](rp2040-pico) | 58 | Hanqaqa | [CERN-OHL-P-2.0](rp2040-pico/LICENSE) | [`53b14b6`](https://github.com/Hanqaqa/Easyduino/tree/53b14b66d64f25c55f88971c1c1b51656126bd30) |

## What is in a folder

| File | What it holds |
|---|---|
| `board.kicad_pcb` | The designer's KiCad file |
| `expected.yaml` | Supply, regulators, line names, what each part does, and healthy ranges |
| `faults.yaml` | Which parts can fail, how, and how likely each is to start with |
| `LICENSE` | The designer's licence |

To add one, see [Adding a board](../docs/RUNNING.md#adding-a-board).
