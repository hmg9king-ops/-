import chess
import pytest
from chessstudio.puzzles import parse_fen, parse_move, validate_solution
from chessstudio.engine import Searcher


def test_starting_fen_is_valid():
    board = parse_fen(chess.STARTING_FEN)
    assert board.legal_moves.count() == 20


def test_parse_san_and_uci():
    board = chess.Board()
    assert parse_move(board, "e4") == chess.Move.from_uci("e2e4")
    assert parse_move(board, "e2e4") == chess.Move.from_uci("e2e4")


def test_invalid_fen_rejected():
    with pytest.raises(ValueError):
        parse_fen("not a fen")


def test_validate_solution():
    ok, san = validate_solution(chess.STARTING_FEN, ["e2e4", "e7e5", "g1f3"])
    assert ok
    assert san == "e4 e5 Nf3"


def test_search_returns_legal_move():
    board = chess.Board()
    result = Searcher(1).analyse(board, 1)
    assert result.best_move in board.legal_moves
    assert result.nodes > 0
