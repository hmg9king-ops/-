"""A small legal-move alpha-beta engine used when Stockfish is unavailable."""
from __future__ import annotations
from dataclasses import dataclass
import chess

MATE = 30_000
INF = 32_000
VALUES = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 335,
          chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}


@dataclass
class SearchResult:
    best_move: chess.Move | None
    score: int
    principal_variation: list[chess.Move]
    depth: int
    nodes: int
    alternatives: list[tuple[chess.Move, int]]


class Searcher:
    def __init__(self, max_depth: int = 3):
        self.max_depth = max(1, min(int(max_depth), 5))
        self.nodes = 0
        self.tt = {}

    @staticmethod
    def evaluate(board: chess.Board) -> int:
        white_score = 0
        for piece_type, value in VALUES.items():
            for color, sign in ((chess.WHITE, 1), (chess.BLACK, -1)):
                for square in board.pieces(piece_type, color):
                    rank = chess.square_rank(square) if color else 7 - chess.square_rank(square)
                    file = chess.square_file(square)
                    center = 3.5 - (abs(3.5-file) + abs(3.5-rank))/2
                    bonus = rank*7 if piece_type == chess.PAWN else int(center*9) if piece_type in (chess.KNIGHT, chess.BISHOP) else rank*2 if piece_type == chess.ROOK else 0
                    white_score += sign * (value + bonus)
        score = white_score if board.turn else -white_score
        return score - (25 if board.is_check() else 0)

    def _ordered_moves(self, board, tt_move=None):
        def priority(move):
            score = 100000 if move == tt_move else 0
            if board.is_capture(move):
                victim = board.piece_at(move.to_square)
                attacker = board.piece_at(move.from_square)
                if victim and attacker:
                    score += 10000 + 10*VALUES[victim.piece_type] - VALUES[attacker.piece_type]
            if move.promotion:
                score += 8000 + VALUES.get(move.promotion, 0)
            if board.gives_check(move):
                score += 500
            return score
        return sorted(list(board.legal_moves), key=priority, reverse=True)

    def _quiescence(self, board, alpha, beta, ply):
        self.nodes += 1
        if board.is_checkmate():
            return -MATE + ply
        if board.is_stalemate() or board.is_insufficient_material() or board.can_claim_draw():
            return 0
        in_check = board.is_check()
        if not in_check:
            stand = self.evaluate(board)
            if stand >= beta:
                return beta
            alpha = max(alpha, stand)
        moves = self._ordered_moves(board)
        for move in moves:
            if not in_check and not (board.is_capture(move) or move.promotion):
                continue
            board.push(move)
            score = -self._quiescence(board, -beta, -alpha, ply+1)
            board.pop()
            if score >= beta:
                return beta
            alpha = max(alpha, score)
        return alpha

    def _negamax(self, board, depth, alpha, beta, ply):
        self.nodes += 1
        if board.is_checkmate():
            return -MATE + ply, []
        if board.is_stalemate() or board.is_insufficient_material() or board.can_claim_draw():
            return 0, []
        if depth <= 0:
            return self._quiescence(board, alpha, beta, ply), []
        key = (board.transposition_key(), depth)
        entry = self.tt.get(key)
        original_alpha = alpha
        tt_move = None
        if entry:
            tt_score, flag, tt_move = entry
            if flag == 0:
                return tt_score, [tt_move] if tt_move else []
            if flag == 1:
                alpha = max(alpha, tt_score)
            elif flag == 2:
                beta = min(beta, tt_score)
            if alpha >= beta:
                return tt_score, [tt_move] if tt_move else []
        best_score, best_move, best_line = -INF, None, []
        for move in self._ordered_moves(board, tt_move):
            board.push(move)
            child_score, child_line = self._negamax(board, depth-1, -beta, -alpha, ply+1)
            score = -child_score
            board.pop()
            if score > best_score:
                best_score, best_move, best_line = score, move, [move] + child_line
            alpha = max(alpha, score)
            if alpha >= beta:
                break
        flag = 2 if best_score <= original_alpha else 0
        if best_score >= beta:
            flag = 1
        self.tt[key] = (best_score, flag, best_move)
        return best_score, best_line

    def analyse(self, board: chess.Board, depth: int | None = None) -> SearchResult:
        if not board.is_valid():
            raise ValueError("وضعیت صفحه شطرنج معتبر نیست.")
        depth = max(1, min(int(depth or self.max_depth), 5))
        self.nodes, self.tt = 0, {}
        if board.is_game_over(claim_draw=True):
            return SearchResult(None, 0, [], depth, 0, [])
        ranked = []
        alpha = -INF
        for move in self._ordered_moves(board):
            board.push(move)
            child_score, line = self._negamax(board, depth-1, -INF, -alpha, 1)
            score = -child_score
            board.pop()
            ranked.append((move, score, [move] + line))
            alpha = max(alpha, score)
        ranked.sort(key=lambda item: item[1], reverse=True)
        if not ranked:
            return SearchResult(None, 0, [], depth, self.nodes, [])
        move, score, line = ranked[0]
        return SearchResult(move, score, line, depth, self.nodes,
                            [(m, s) for m, s, _ in ranked[:8]])
