from pathlib import Path

import pytest

from backend.board.parse import load_board

BOARDS = Path(__file__).resolve().parents[1] / "boards"
BOARD_IDS = sorted(p.parent.name for p in BOARDS.glob("*/board.kicad_pcb"))


@pytest.fixture(scope="session")
def boards():
    return {b: load_board(BOARDS / b / "board.kicad_pcb") for b in BOARD_IDS}
