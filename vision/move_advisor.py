"""Best next move for OUR side, using the game rules in game/tictactoe.py (teammate's code).

    from vision.move_advisor import best_move
    adv = best_move(state.cells, me="X")     # cells from BoardReader: '.', 'X', 'O' row-major
    adv.cell      # 0..8 to play, or None if the game is over
    adv.status    # 'play', 'X wins', 'O wins', 'draw'

Why a wrapper instead of calling tictactoe.minimax() directly: tictactoe.player() decides whose
turn it is by counting pieces and assumes X always moves first. Here we say which side we are
(switchable in live.py), so the search uses that player instead. The win/draw rules
(winner, terminal, actions, utility) are reused unchanged from game/tictactoe.py.
The search also prefers faster wins and slower losses, so it takes an immediate win when one exists.
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # repo root, for game/
from game import tictactoe as ttt  # noqa: E402


@dataclass
class Advice:
    cell: int | None          # 0..8 (row-major) or None
    status: str               # 'play', 'X wins', 'O wins', 'draw'
    score: int = 0            # >0 we can force a win, 0 draw with best play, <0 we lose vs perfect play
    odd_counts: bool = False  # X/O counts differ by more than 1: not a position from a real game

    def __str__(self):
        if self.cell is None:
            return self.status
        r, c = divmod(self.cell, 3)
        outlook = "winning" if self.score > 0 else "losing" if self.score < 0 else "draw"
        warn = " [piece counts don't match a real game]" if self.odd_counts else ""
        return f"play cell {self.cell} (row {r}, col {c}) - {outlook} with best play{warn}"


def to_board(cells):
    """Vision cells ('.', 'X', 'O') -> the 3x3 list format game/tictactoe.py uses (None = empty)."""
    vals = [None if c == "." else c for c in cells]
    return [vals[0:3], vals[3:6], vals[6:9]]


def _other(p):
    return ttt.O if p == ttt.X else ttt.X


def _place(board, action, p):
    b = [row[:] for row in board]
    b[action[0]][action[1]] = p
    return b


@lru_cache(maxsize=None)
def _search(key: str, to_move: str, me: str) -> int:
    """Score from OUR point of view: + win (bigger = sooner), - loss (smaller = sooner), 0 draw."""
    board = [[None if ch == "." else ch for ch in key[r * 3:r * 3 + 3]] for r in range(3)]
    if ttt.terminal(board):
        w = ttt.winner(board)
        empties = key.count(".")
        if w is None:
            return 0
        return (1 + empties) if w == me else -(1 + empties)
    scores = [_search(_key(_place(board, a, to_move)), _other(to_move), me) for a in ttt.actions(board)]
    return max(scores) if to_move == me else min(scores)


def _key(board):
    return "".join("." if v is None else v for row in board for v in row)


def best_move(cells, me: str = "X") -> Advice:
    board = to_board(cells)
    nx, no = sum(c == "X" for c in cells), sum(c == "O" for c in cells)
    odd = abs(nx - no) > 1        # still give a move (handy when testing with random layouts)
    w = ttt.winner(board)
    if w is not None:
        return Advice(None, f"{w} wins")
    if ttt.terminal(board):
        return Advice(None, "draw")
    best, best_score = None, -math.inf
    for a in sorted(ttt.actions(board)):          # sorted: same answer every time
        sc = _search(_key(_place(board, a, me)), _other(me), me)
        if sc > best_score:
            best, best_score = a, sc
    return Advice(best[0] * 3 + best[1], "play", int(best_score), odd)
