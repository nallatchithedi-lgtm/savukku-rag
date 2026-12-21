import html, json, os, re, sqlite3, sys
from pathlib import Path

RAW_DIR = Path("raw")
DB_PATH = "savukku.db"
TAG_RE = re.compile(r"<[^>]+>")
TS_RE = re.compile(r"^(\d+):(\d+):(\d+)\.\d+\s*-->")


def parse_vtt(vtt_path: Path, chunk_words: int = 250):
    lines = vtt_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    segments, last_text, cur_sec = [], "", 0

    for line in lines:
        m = TS_RE.match(line.strip())
        if m:
            h, mn, s = map(int, m.groups())
            cur_sec = h * 3600 + mn * 60 + s
            continue
        if not line.strip() or line.startswith(("WEBVTT", "Kind:", "Language:")):
            continue
        clean = html.unescape(TAG_RE.sub("", line)).strip()
        if not clean or clean == last_text or clean in last_text:
            continue
        segments.append((cur_sec, clean))
        last_text = clean

    chunks, buf, start_sec, word_count = [], [], 0, 0
    for sec, txt in segments:
        if not buf:
            start_sec = sec
        buf.append(txt)
        word_count += len(txt.split())
        if word_count >= chunk_words:
            chunks.append((start_sec, " ".join(buf)))
            buf, word_count = [], 0
    if buf:
        chunks.append((start_sec, " ".join(buf)))
    return chunks


def build_db():
    con = sqlite3.connect(DB_PATH)
    con.execute("DROP TABLE IF EXISTS chunks")
    con.execute(
        """CREATE VIRTUAL TABLE chunks USING fts5(
            video_id UNINDEXED,
            upload_date UNINDEXED,
            title,
            start_sec UNINDEXED,
            text,
            tokenize='ascii'
        )"""
    )
    vtts = sorted(RAW_DIR.glob("*.ta-orig.vtt"))
    total_chunks = 0
    for vtt in vtts:
        base = vtt.name.replace(".ta-orig.vtt", "")
        info_path = RAW_DIR / f"{base}.info.json"
        if not info_path.exists():
            continue
        info = json.loads(info_path.read_text(encoding="utf-8"))
        vid = info.get("id", base.split("_")[-1])
        date = info.get("upload_date", "")
        title = info.get("title", "")
        rows = [(vid, date, title, sec, txt) for sec, txt in parse_vtt(vtt)]
        con.executemany("INSERT INTO chunks VALUES (?, ?, ?, ?, ?)", rows)
        total_chunks += len(rows)
    con.commit()
    con.close()
    print(f"Indexed {len(vtts)} videos -> {total_chunks} chunks in {DB_PATH}")


def search_fts(terms: list[str], limit: int = 12):
    con = sqlite3.connect(DB_PATH)
    safe = [f'"{t.strip().replace(chr(34), "")}"' for t in terms if t.strip()]
    if not safe:
        return []
    fts_q = " OR ".join(safe)
    rows = con.execute(
        """SELECT video_id, upload_date, title, start_sec, text
           FROM chunks WHERE chunks MATCH ?
           ORDER BY bm25(chunks) LIMIT ?""",
        (fts_q, limit),
    ).fetchall()
    con.close()
    return rows


def ask(query: str):
    api_key = os.getenv("GEMINI_API_KEY")
    terms = [query]
    client = None

    if api_key:
        from google import genai
        client = genai.Client(api_key=api_key)
        exp = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=(
                f"Give 4-6 short search phrases (English + Tamil script spellings) "
                f"for YouTube Tamil political transcripts matching: {query}\n"
                f"Return ONLY a comma-separated list, nothing else."
            ),
        )
        extra = [t.strip() for t in exp.text.split(",") if t.strip()]
        terms = list(dict.fromkeys([query] + extra))
        print(f"Searching terms: {terms}\n")

    rows = search_fts(terms)
    if not rows:
        print("No matches found.")
        return

    context_blocks = []
    for i, (vid, date, title, sec, txt) in enumerate(rows, 1):
        url = f"https://www.youtube.com/watch?v={vid}&t={sec}s"
        mm, ss = divmod(sec, 60)
        hh, mm = divmod(mm, 60)
        ts = f"{hh}:{mm:02d}:{ss:02d}" if hh else f"{mm:02d}:{ss:02d}"
        print(f"[{i}] {date} | {title}\n    {ts} -> {url}")
        context_blocks.append(f"[{i}] ({date} | {title} | {url})\n{txt}")

    if client:
        print("\n--- Summary ---\n")
        ans = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=(
                f"User asked: {query}\n\n"
                f"Using ONLY these Tamil transcript excerpts, summarize what was said "
                f"in English. Cite the exact [number] and timestamp URL for each claim. "
                f"Say if nothing relevant appears.\n\n" + "\n\n".join(context_blocks)
            ),
        )
        print(ans.text)
        client.close()


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "index":
        build_db()
    elif len(sys.argv) >= 3 and sys.argv[1] == "ask":
        ask(" ".join(sys.argv[2:]))
    else:
        print("Usage:\n  python mvp.py index\n  python mvp.py ask <your question>")
