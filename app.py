from __future__ import annotations
import json
import streamlit as st
import chess
import chess.svg
from chessstudio.engine import Searcher, MATE
from chessstudio.puzzles import generate_from_pgn, parse_fen, parse_move, puzzle_to_dict, validate_solution

st.set_page_config(page_title="Chess Puzzle Studio", page_icon="♟", layout="wide")
st.title("♟ Chess Puzzle Studio")
st.caption("سازنده، یابنده و تحلیل‌گر پازل شطرنج — موتور جست‌وجوی داخلی، بدون نیاز اجباری به Stockfish")
DEFAULT_FEN = chess.STARTING_FEN


def render_board(board, size=480):
    st.image(chess.svg.board(board=board, size=size, coordinates=True).encode("utf-8"), use_container_width=False)


def score_text(score):
    return "مات در چند حرکت" if abs(score) >= MATE-100 else f"{score/100:+.2f} پیاده"


tab_solve, tab_make, tab_check, tab_about = st.tabs(["🔎 پازل‌یاب و تحلیل", "🧩 پازل‌ساز از PGN", "✅ بررسی پاسخ", "📘 راهنما"])

with tab_solve:
    st.subheader("تحلیل موقعیت و پیدا کردن بهترین حرکت")
    fen = st.text_input("FEN موقعیت", value=DEFAULT_FEN, key="solve_fen")
    depth = st.slider("عمق جست‌وجو", 1, 5, 3, key="solve_depth",
                      help="عمق بیشتر زمان بیشتری می‌گیرد؛ موتور داخلی برای تحلیل سبک است.")
    try:
        board = parse_fen(fen)
        left, right = st.columns([1, 1])
        with left:
            render_board(board)
            st.write("نوبت:", "سفید" if board.turn else "سیاه")
            st.code(board.fen(), language="text")
        with right:
            if st.button("تحلیل موقعیت", type="primary", key="analyse"):
                with st.spinner("در حال جست‌وجوی حرکت‌های قانونی..."):
                    result = Searcher(depth).analyse(board, depth)
                st.session_state["last_analysis"] = {
                    "fen": fen, "best": result.best_move.uci() if result.best_move else None,
                    "score": result.score, "pv": [m.uci() for m in result.principal_variation],
                    "alternatives": [(m.uci(), s) for m, s in result.alternatives],
                    "nodes": result.nodes, "depth": result.depth}
            data = st.session_state.get("last_analysis")
            if data and data["fen"] == fen:
                st.success("بهترین حرکت: " + (board.san(chess.Move.from_uci(data["best"])) if data["best"] else "وجود ندارد"))
                st.metric("ارزیابی از دید بازیکنِ نوبت", score_text(data["score"]))
                st.write("خط پیشنهادی (UCI):", " ".join(data["pv"]) or "—")
                st.caption(f"عمق: {data['depth']} | گره‌های بررسی‌شده: {data['nodes']:,}")
                st.markdown("**حرکت‌های برتر**")
                for uci, score in data["alternatives"]:
                    st.write(f"{board.san(chess.Move.from_uci(uci))} ({uci}) — {score_text(score)}")
    except ValueError as exc:
        st.error(str(exc))

    st.divider()
    st.markdown("**آزمودن یک حرکت دستی**")
    manual = st.text_input("حرکت به صورت SAN یا UCI (مثلاً Nf3 یا g1f3)", key="manual_move")
    if st.button("اعمال حرکت", key="apply_manual"):
        try:
            b = parse_fen(fen)
            mv = parse_move(b, manual)
            st.session_state["manual_san"] = b.san(mv)
            b.push(mv)
            st.session_state["manual_after"] = b.fen()
        except ValueError as exc:
            st.error(str(exc))
    if st.session_state.get("manual_after"):
        st.info(f"حرکت ثبت‌شده: {st.session_state.get('manual_san')}")
        render_board(parse_fen(st.session_state["manual_after"]), 360)

with tab_make:
    st.subheader("ساخت پازل از فایل بازی PGN")
    st.write("فایل PGN را بارگذاری کن. برنامه موقعیت‌هایی را پیدا می‌کند که یک حرکت نسبت به گزینه‌های دیگر برتری تاکتیکی قابل‌توجهی دارد.")
    uploaded = st.file_uploader("فایل PGN", type=["pgn", "txt"])
    c1, c2, c3 = st.columns(3)
    with c1:
        scan_depth = st.selectbox("عمق تحلیل", [1, 2, 3], index=1)
    with c2:
        max_positions = st.number_input("حداکثر موقعیت بررسی‌شده", 10, 300, 60, step=10)
    with c3:
        gap = st.slider("حداقل اختلاف حرکت اول و دوم (cp)", 50, 500, 120, 10)
    if st.button("ساخت پازل‌ها", type="primary", disabled=uploaded is None):
        try:
            pgn_text = uploaded.getvalue().decode("utf-8-sig", errors="replace")
            with st.spinner("در حال بررسی بازی‌ها..."):
                puzzles = generate_from_pgn(pgn_text, int(scan_depth), int(max_positions), int(gap))
            st.session_state["generated_puzzles"] = [puzzle_to_dict(p) for p in puzzles]
            st.success(f"{len(puzzles)} پازل کاندید پیدا شد.")
        except Exception as exc:
            st.error(f"ساخت پازل ناموفق بود: {exc}")
    puzzles = st.session_state.get("generated_puzzles", [])
    if puzzles:
        st.download_button("دانلود پازل‌ها (JSON)", json.dumps(puzzles, ensure_ascii=False, indent=2),
                           "chess_puzzles.json", "application/json")
        for index, item in enumerate(puzzles):
            with st.expander(f"پازل {index+1} — نوبت {item['side_to_move']} | امتیاز تخمینی {item['rating_hint']}"):
                render_board(parse_fen(item["fen"]), 360)
                st.code(item["fen"])
                st.write("خط پیشنهادی UCI:", " ".join(item["solution_uci"]))
                st.caption(item["explanation"])

with tab_check:
    st.subheader("بررسی پاسخ پازل")
    check_fen = st.text_area("FEN پازل", value=DEFAULT_FEN, height=90)
    check_moves = st.text_input("خط پاسخ؛ حرکت‌ها را با فاصله جدا کن", placeholder="e2e4 e7e5 g1f3")
    if st.button("بررسی قانونی بودن خط"):
        try:
            valid, notation = validate_solution(check_fen, check_moves.split())
            if valid:
                st.success("تمام حرکت‌ها قانونی هستند.")
                st.write("ثبت به صورت SAN:", notation)
            else:
                st.error(notation)
        except ValueError as exc:
            st.error(str(exc))

with tab_about:
    st.subheader("راهنمای امکانات")
    st.markdown("""
- **پازل‌یاب:** موقعیت را با FEN وارد کن تا موتور داخلی حرکت‌های قانونی را جست‌وجو کند.
- **پازل‌ساز:** بازی PGN را می‌خواند و موقعیت‌های دارای اختلاف ارزیابی زیاد بین حرکت اول و دوم را به‌عنوان پازل کاندید استخراج می‌کند.
- **بررسی پاسخ:** قانونی بودن یک خط حرکت SAN یا UCI را بررسی می‌کند.
- **خروجی:** پازل‌های ساخته‌شده به‌صورت JSON قابل دانلود هستند.

**محدودیت مهم:** موتور داخلی یک جست‌وجوگر سبک آموزشی است، نه موتور سطح حرفه‌ای. رتبه‌بندی پازل‌ها تخمینی است. برای ارزیابی دقیق‌تر می‌توان Stockfish را در نسخه بعدی به‌عنوان موتور خارجی متصل کرد.
""")
    st.code("pip install -r requirements.txt\nstreamlit run app.py", language="bash")
