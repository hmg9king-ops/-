"""Puzzle import, generation and solution validation."""
from __future__ import annotations
from dataclasses import dataclass
import io
import chess
import chess.pgn
from .engine import Searcher


@dataclass
class Puzzle:
    fen: str
    solution_uci: list[str]
    side_to_move: str
    rating_hint: int
    source: str = "generated"
    explanation: str = ""


def parse_fen(fen: str) -> chess.Board:
    try:
        board = chess.Board(fen.strip())
    except Exception as exc:
        raise ValueError(f"FEN قابل خواندن نیست: {exc}") from exc
    if not board.is_valid():
        raise ValueError("FEN از نظر قوانین شطرنج معتبر نیست.")
    return board


def parse_move(board: chess.Board, move_text: str) -> chess.Move:
    text = move_text.strip()
    if not text:
        raise ValueError("حرکتی وارد نشده است.")
    try:
        move = chess.Move.from_uci(text.lower())
        if move in board.legal_moves:
            return move
    except ValueError:
        pass
    try:
        return board.parse_san(text)
    except ValueError as exc:
        raise ValueError("حرکت معتبر نیست؛ از SAN مثل Nf3 یا UCI مثل g1f3 استفاده کن.") from exc


def solve_position(fen: str, depth: int = 3):
    board = parse_fen(fen)
    return board, Searcher(depth).analyse(board, depth)


def validate_solution(fen: str, moves: list[str]) -> tuple[bool, str]:
    board = parse_fen(fen)
    if not moves:
        return False, "خط حل خالی است."
    sans = []
    for token in moves:
        move = parse_move(board, token)
        sans.append(board.san(move))
        board.push(move)
    return True, " ".join(sans)


def generate_from_pgn(pgn_text: str, depth: int = 2, max_positions: int = 30,
                      min_gap_cp: int = 120, min_best_cp: int = 80) -> list[Puzzle]:
    stream = io.StringIO(pgn_text)
    puzzles, scanned = [], 0
    searcher = Searcher(depth)
    while scanned < max_positions:
        game = chess.pgn.read_game(stream)
        if game is None:
            break
        board = game.board()
        for move in game.mainline_moves():
            if scanned >= max_positions:
                break
            if board.is_valid() and not board.is_game_over():
                try:
                    result = searcher.analyse(board, depth)
                    scanned += 1
                    if len(result.alternatives) >= 2:
                        first, first_score = result.alternatives[0]
                        _, second_score = result.alternatives[1]
                        gap = first_score - second_score
                        if first_score >= min_best_cp and gap >= min_gap_cp:
                            puzzles.append(Puzzle(
                                fen=board.fen(),
                                solution_uci=[m.uci() for m in result.principal_variation[:4]],
                                side_to_move="سفید" if board.turn else "سیاه",
                                rating_hint=max(600, min(2400, 900 + gap//2)),
                                source="PGN",
                                explanation=f"حرکت برتر نسبت به گزینه دوم حدود {gap} سانتی‌پیاده بهتر ارزیابی شده است."
                            ))
                except (ValueError, AssertionError):
                    pass
            board.push(move)
    return puzzles


def puzzle_to_dict(puzzle: Puzzle) -> dict:
    return {"fen": puzzle.fen, "solution_uci": puzzle.solution_uci,
            "side_to_move": puzzle.side_to_move, "rating_hint": puzzle.rating_hint,
            "source": puzzle.source, "explanation": puzzle.explanation}
