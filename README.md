# Chess Puzzle Studio

A Persian-language chess puzzle finder, PGN-based puzzle candidate generator, and legal-line checker built with Python, Streamlit, and python-chess.

## Features

- Analyse a position from FEN and show the best move, evaluation, principal variation, and candidate alternatives.
- Import PGN games and extract tactical puzzle candidates by comparing the top two searched moves.
- Validate answer lines in SAN or UCI notation.
- Export generated puzzle candidates as JSON.
- Built-in alpha-beta searcher; Stockfish is not required.

## Run locally

Python 3.10+ is required.

    python -m venv .venv
    pip install -r requirements.txt
    streamlit run app.py

## Engine notes

The built-in engine uses legal move generation, alpha-beta negamax, move ordering, a transposition table, and capture-focused quiescence search. It is an educational lightweight engine, not comparable to Stockfish. Puzzle ratings are estimates, and shallow searches can miss deeper tactics.

## Tests

    pytest -q

## Layout

    app.py
    chessstudio/
      __init__.py
      engine.py
      puzzles.py
    tests/
      test_core.py
    requirements.txt
