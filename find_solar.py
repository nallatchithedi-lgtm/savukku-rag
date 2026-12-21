import os
import sqlite3
from google import genai

DB_PATH = "savukku.db"
MODEL = "gemini-3.5-flash-lite"

# 1. Pull candidate chunks from SQLite FTS5 (newest videos first)
con = sqlite3.connect(DB_PATH)
fts_query = (
    '("திருநெல்வேலி" OR "நெல்லை" OR "பாளையங்கோட்டை" OR "கயத்தாறு" OR "தூத்துக்குடி" '
    'OR "சோலார்" OR "solar" OR "காற்றாலை" OR "ரெட்டின்" OR "RedInn" OR "மேக்ஸ்" '
    'OR "சரோஜா" OR "ஸ்பீடு பூமி") '
    'AND ("சோலார்" OR "solar" OR "எஃப்ஐஆர்" OR "FIR" OR "சிஎஸ்ஆர்" OR "CSR" '
    'OR "புகார்" OR "நிலம்" OR "மோசடி" OR "24" OR "காவல்" OR "போலீஸ்")'
)

rows = con.execute(
    """SELECT video_id, upload_date, title, start_sec, text
       FROM chunks
       WHERE chunks MATCH ?
       ORDER BY upload_date DESC, start_sec ASC
       LIMIT 25""",
    (fts_query,),
).fetchall()
con.close()

if not rows:
    print("No matching chunks found in savukku.db. Try checking total indexed rows:")
    con = sqlite3.connect(DB_PATH)
    print("Total chunks:", con.execute("SELECT COUNT(*) FROM chunks").fetchone()[0])
    con.close()
    raise SystemExit(0)

print(f"Found {len(rows)} candidate chunks (newest first). Sending to {MODEL}...\n")

context_blocks = []
for i, (vid, date, title, sec, txt) in enumerate(rows, 1):
    mm, ss = divmod(sec, 60)
    hh, mm = divmod(mm, 60)
    ts = f"{hh}:{mm:02d}:{ss:02d}" if hh else f"{mm:02d}:{ss:02d}"
    url = f"https://www.youtube.com/watch?v={vid}&t={sec}s"
    context_blocks.append(f"[{i}] Date: {date} | Time: {ts} | Title: {title}\nURL: {url}\nTranscript:\n{txt}")

prompt = """You are an investigative researcher analyzing noisy YouTube Tamil auto-captions (ta-orig).
Remember: ASR often mangles English names, places, and legal terms (e.g., "FIR", "CSR", "RedInn Energy", "Max Space Realty", "DSP Saroja", "Kayathar").

Target issue to locate:
- The latest mention of a **Tirunelveli solar plant / solar power / land fraud** issue where **police allegedly refused/failed to register an FIR** (or kept it at CSR stage / referred it to RDO / peace committee).
- Also flag any mention of: RedInn Energy, Max Space Realty LLP, ₹24 crore, 1,200 acres, Thoothukudi solar/wind land, DSP Saroja (CCB Tirunelveli City), or Speed Boomi Promoters LLP (Kayathar).

Using ONLY the transcript chunks below:
1. List every relevant match ordered from **latest date to oldest**.
2. For each match, give:
   - Exact citation `[#]`, upload date, timestamp, and URL
   - Short English summary of what Savukku Shankar actually said
   - Brief verbatim Tamil quote (if present) proving it
   - Verdict: **DIRECT MATCH**, **POSSIBLE/RELATED**, or **UNRELATED**
3. Clearly state at the end if NONE of the chunks directly match the solar-plant FIR complaint.

Chunks:
""" + "\n\n---\n\n".join(context_blocks)

api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    raise SystemExit("GEMINI_API_KEY is not exported in this terminal session.")

client = genai.Client(api_key=api_key)
resp = client.models.generate_content(
    model=MODEL,
    contents=prompt,
)
print(resp.text)
client.close()
