"""Voice-over with Kokoro (local, Apache-2.0, free for commercial use) plus word timings.

Each segment is synthesized separately, so segment boundaries are exact. Word timings
inside a segment are first estimated from character weights; studio/align.py then replaces
them with times measured by Whisper where the transcript matches the script.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import soundfile as sf

from .config import MODELS_DIR

LEAD_IN = 0.35     # seconds of silence before the first word
GAP = 0.12         # pause between segments
TAIL = 0.6         # silence after the last word

_kokoro = None


def _engine():
    global _kokoro
    if _kokoro is None:
        from kokoro_onnx import Kokoro
        model = MODELS_DIR / "kokoro-v1.0.onnx"
        voices = MODELS_DIR / "voices-v1.0.bin"
        if not model.exists():
            raise SystemExit("Kokoro model missing. Run scripts/setup.sh first.")
        _kokoro = Kokoro(str(model), str(voices))
    return _kokoro


_MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"

_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
         "sixteen seventeen eighteen nineteen").split()
_TENS = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty", 6: "sixty", 7: "seventy", 8: "eighty", 9: "ninety"}
_ORD_IRREGULAR = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth",
                  "nine": "ninth", "twelve": "twelfth"}


def ordinal_words(n: int) -> str:
    """1 -> "first", 8 -> "eighth", 22 -> "twenty-second" (1-99)."""
    if n < 20:
        parts = [_ONES[n]]
    else:
        tens, ones = divmod(n, 10)
        parts = [_TENS[tens]] + ([_ONES[ones]] if ones else [])
    last = parts[-1]
    parts[-1] = _ORD_IRREGULAR.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th")
    return "-".join(parts)


def _spoken_dates(t: str) -> str:
    """Dates and ordinals as words, so the voice says "the eighth of October" and never "8" or "t h"."""
    day = r"(\d{1,2})(?:st|nd|rd|th)?"
    # "8 Oct", "Oct. 8" -> full month name first
    abbr = {"Jan": "January", "Feb": "February", "Mar": "March", "Apr": "April", "Jun": "June", "Jul": "July",
            "Aug": "August", "Sep": "September", "Sept": "September", "Oct": "October", "Nov": "November",
            "Dec": "December"}
    ab = "|".join(abbr)
    t = re.sub(rf"\b{day}\s+({ab})\b", lambda m: m[0].split()[0] + " " + abbr[m[2]], t)
    t = re.sub(rf"\b({ab})\b\.?\s+(?=\d{{1,2}}\b)", lambda m: abbr[m[1]] + " ", t)
    ok = lambda d: 1 <= int(d) <= 31
    # "8 October", "8th of October", "the 8 October" -> "the eighth of October"
    t = re.sub(rf"\b(?:[Tt]he\s+)?{day}\s+(?:of\s+)?({_MONTHS})\b",
               lambda m: f"the {ordinal_words(int(m[1]))} of {m[2]}" if ok(m[1]) else m[0], t)
    # "October 8", "October 8th, 1784" -> "October eighth" (a four-digit year is left alone)
    t = re.sub(rf"\b({_MONTHS})\s+{day}\b(?![\d.,]\d)",
               lambda m: f"{m[1]} {ordinal_words(int(m[2]))}" if ok(m[2]) else m[0], t)
    # any other "10th", "21st", "the 3rd" -> "tenth", "twenty-first", "the third"
    return re.sub(r"\b(\d{1,2})(st|nd|rd|th)\b", lambda m: ordinal_words(int(m[1])) if int(m[1]) > 0 else m[0], t)



# Words the voice says wrong as written, and a spelling it says right ("Pokémon" came out as "PAH-kay-mun").
SAY_AS = {"pokémon": "Pokemon", "Pénaud": "Paynoh", "Penaud": "Paynoh", "Lilienthal": "Lilly-en-tahl",
          "Hunaudières": "Oonoh-dyair", "Archdeacon": "Arch-deacon",
          "Wernher": "Verner", "Le Mans": "Luh Mahn",
          # shared starter list (docs/quality-rules-2026-12-07.md §2, tested on Kokoro; no hyphens in new ones)
          "Monkey D. Luffy": "Monkey Dee Loofy", "Gol D. Roger": "Gol Dee Roger", "Luffy": "Loofy",
          "Usopp": "Oosop", "Pikachu": "Peekachoo", "Shueisha": "Shooaysha"}
# the script's own `pronounce` list ({"Name": "respelling"}), set by hx.voice() for one run
PRONOUNCE: dict[str, str] = {}

# a caption line should not end on these (it reads as a broken phrase: "the / controls")
WEAK_END = {"a", "an", "the", "of", "to", "in", "on", "at", "for", "and", "but", "or", "with", "by", "from", "as",
            "his", "her", "their", "its", "my", "our", "your", "that", "this"}


_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen " \
        "seventeen eighteen nineteen".split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def _two(n: int) -> str:
    if n < 20:
        return _ONES[n]
    return _TENS[n // 10] + ("" if n % 10 == 0 else "-" + _ONES[n % 10])


def year_words(y: int) -> str:
    """Owner's rule (all channels): 1995 nineteen ninety-five, 1905 nineteen oh-five, 1900 nineteen hundred,
    2008 two thousand eight (US), 2012 twenty twelve. Never "hundred and"."""
    hi, lo = divmod(y, 100)
    if 2000 <= y <= 2009:
        return "two thousand" + ("" if lo == 0 else " " + _ONES[lo])
    if lo == 0:
        return _two(hi) + " hundred"
    if lo < 10:
        return f"{_two(hi)} oh-{_ONES[lo]}"
    return f"{_two(hi)} {_two(lo)}"


def _decade_words(y: int) -> str:
    """1990s nineteen nineties, 1900s nineteen hundreds, 2000s two thousands, 2010s twenty tens."""
    if y == 2000:
        return "two thousands"
    w = year_words(y)
    if w.endswith("hundred"):
        return w + "s"
    head, last = w.rsplit(" ", 1)
    last = last[:-1] + "ies" if last.endswith("y") else last + "s"
    return f"{head} {last}"


# a 4-digit number is a year unless it is money or a count ("1500 feet"); counts in scripts carry a comma (2,000)
_COUNT_AFTER = r"(?!\s+(?:feet|foot|miles?|meters?|metres?|kilometres?|kilometers?|km|people|men|women|workers|" \
               r"dollars|pounds|tons?|tonnes|times|copies|units|pages|rockets|flights|patents|horsepower|hp|mph|" \
               r"degrees|yards|cubic|square|pieces)\b)"


def _spoken_years(t: str) -> str:
    t = re.sub(r"(?<![\d$£€.,])\b(1[1-9]\d\d|20\d\d)'?s\b", lambda m: _decade_words(int(m[1])), t)
    return re.sub(rf"(?<![\d$£€.,])\b(1[1-9]\d\d|20\d\d)\b(?![.,]\d){_COUNT_AFTER}",
                  lambda m: year_words(int(m[1])), t)


# Voice & Delivery (docs/voice-delivery.md, measured on Kokoro/espeak): compound nouns joined get one stress
# ("highschool") instead of two ("HIGH. SCHOOL."). Only the tested pairs: joining breaks others (interest rate).
COMPOUNDS = ["high school", "stock market", "bull market", "bear market", "credit card", "real estate",
             "gold rush", "break even", "video game", "card game", "bubble burst", "web site", "middle class",
             "health care", "short squeeze", "hedge fund", "bank run", "chip maker", "car maker", "drug maker",
             "news paper", "work force", "head quarters", "life savings", "pay check"]


ABBREV = [(r"\bvs\.", "versus"), (r"\be\.g\.,?", "for example,"), (r"\bi\.e\.,?", "that is,"),
          (r"\betc\.", "and so on."), (r"\bapprox\.", "about"), (r"\bU\.S\.A\.", "USA"),
          (r"\bU\.S\.", "US"), (r"\bU\.K\.", "UK")]
_ROMAN = {"II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10, "XI": 11,
          "XII": 12, "XIII": 13, "XIV": 14, "XV": 15, "XVI": 16, "XVII": 17, "XVIII": 18, "XIX": 19, "XX": 20}
_ORD = {1: "First", 2: "Second", 3: "Third", 4: "Fourth", 5: "Fifth", 6: "Sixth", 7: "Seventh", 8: "Eighth",
        9: "Ninth", 10: "Tenth", 11: "Eleventh", 12: "Twelfth", 13: "Thirteenth", 14: "Fourteenth",
        15: "Fifteenth", 16: "Sixteenth", 17: "Seventeenth", 18: "Eighteenth", 19: "Nineteenth", 20: "Twentieth"}


def _compounds(t: str) -> str:
    for c in COMPOUNDS:
        a, b = c.split()
        t = re.sub(rf"\b({a})\s+({b})(s?)\b", lambda m: m[1] + m[2] + m[3], t, flags=re.I)
    return t


_CARDINAL_BEFORE = {"war", "apollo", "gemini", "saturn", "mercury", "chapter", "part", "type", "mark", "class",
                    "title", "act", "book", "volume", "super"}


def _roman(m: re.Match) -> str:
    n = _ROMAN[m[2]]
    if len(m[2]) == 1 and m[1].lower() not in _CARDINAL_BEFORE:  # "Malcolm X", "the German V" stay as written
        return m[0]
    if m[1].lower() in _CARDINAL_BEFORE:
        return f"{m[1]} {_ONES[n].capitalize()}"
    return f"{m[1]} the {_ORD[n]}"


def delivery(t: str) -> str:
    """Spoken text only: dashes and parentheses become pauses, abbreviations and Roman numerals become words,
    tested compound nouns are joined. Captions keep the script."""
    for pat, said in ABBREV:
        t = re.sub(pat, said, t, flags=re.I)
    t = re.sub(r"\b([A-Z][a-z]+) (" + "|".join(sorted(_ROMAN, key=len, reverse=True)) + r")\b(?![-.\w])", _roman, t)
    t = re.sub(r"\s*\(\s*([^()]*?)\s*\)\s*([.,;:!?]?)", lambda m: f", {m[1]}{m[2] or ','} ", t)
    # a dash between words: before a capitalised new clause a full stop, else a comma
    dash = r"(?:\s*(?:—|–|--)\s*|\s+-\s+)"
    t = re.sub(r"(?<=[a-z0-9])" + dash + r"(?=(?:Then|But|And|So|It|He|She|They|We|This|That|There)\b)", ". ", t)
    t = re.sub(dash, ", ", t)
    t = re.sub(r",\s*,", ",", t)
    t = re.sub(r",\s*([.!?:;])", r"\1", t)
    t = re.sub(r"^\s*,\s*", "", t)
    return _compounds(t)


def speakable(text: str, years: bool = True) -> str:
    """Make numbers and symbols read naturally. *keyword* markup (gold captions) is not spoken."""
    t = _spoken_dates(text.replace("*", ""))
    if years:  # Whisper writes years as digits, so alignment compares with years=False
        t = _spoken_years(t)
    t = delivery(t)
    for word, said in {**PRONOUNCE, **SAY_AS}.items():  # the tested shared list wins over a script's own
        t = re.sub(r"(?<!\w)" + re.escape(word) + r"(?!\w)", said, t, flags=re.I)
    # "$3.6 million" / "$3.6M" -> "3.6 million dollars" (the amount first, then "dollars")
    scale = {"k": "thousand", "m": "million", "b": "billion", "bn": "billion", "t": "trillion"}
    t = re.sub(r"\$(\d[\d,]*(?:\.\d+)?)\s?(thousand|million|billion|trillion|bn|[KMBT])\b",
               lambda m: f"{m[1]} {scale.get(m[2].lower(), m[2].lower())} dollars", t, flags=re.I)
    t = re.sub(r"\$(\d[\d,]*(?:\.\d+)?)", r"\1 dollars", t)
    t = re.sub(r"(\d)%", r"\1 percent", t)
    t = re.sub(r"(\d),(\d{3})", r"\1\2", t)
    t = t.replace("&", " and ")
    t = t.replace("ETF", "E T F")
    return re.sub(r"\s+", " ", t).strip()


def _word_weights(words: list[str]) -> list[float]:
    weights = []
    for w in words:
        spoken = speakable(w)
        weight = max(len(re.sub(r"[^\w]", "", spoken)), 1) + 1.5
        if w.endswith((".", "!", "?")):
            weight += 4.0
        elif w.endswith((",", ";", ":")):
            weight += 2.0
        weights.append(weight)
    return weights


def voice_style(voice: str):
    """A Kokoro voice name, or a blend written "am_michael:0.5+am_onyx:0.5" (the channel's own narrator)."""
    if "+" not in voice and ":" not in voice:
        return voice
    k = _engine()
    parts = [p.split(":") for p in voice.split("+")]
    return sum(k.get_voice_style(name) * float(w) for name, w in parts)


def synthesize(segments: list[dict], voice: str, speed: float, out_wav: Path) -> dict:
    """Each segment may set its own `speed` (delivery: slower for a quote or the closing line)."""
    kokoro = _engine()
    sr_out = None
    chunks: list[np.ndarray] = []
    t = LEAD_IN
    seg_timings = []
    words_out = []
    for i, seg in enumerate(segments):
        text = seg["narration"].strip()
        audio, sr = kokoro.create(speakable(text), voice=voice_style(voice), speed=seg.get("speed", speed), lang="en-us")
        sr_out = sr_out or sr
        if not chunks:
            chunks.append(np.zeros(int(LEAD_IN * sr), dtype=np.float32))
        dur = len(audio) / sr
        start, end = t, t + dur
        words = text.split()
        weights = _word_weights(words)
        total = sum(weights)
        cursor = start
        for w, wt in zip(words, weights):
            wd = dur * wt / total
            words_out.append({"text": w, "start": round(cursor, 3), "end": round(cursor + wd, 3), "segment": i})
            cursor += wd
        seg_timings.append({"index": i, "kind": seg["kind"], "start": round(start, 3), "end": round(end, 3)})
        chunks.append(audio.astype(np.float32))
        gap = seg.get("pause_after", GAP) if i < len(segments) - 1 else TAIL
        chunks.append(np.zeros(int(gap * sr), dtype=np.float32))
        t = end + gap
    wav = np.concatenate(chunks)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out_wav, wav, sr_out)
    return {"duration": round(len(wav) / sr_out, 3), "segments": seg_timings, "words": words_out}


def caption_groups(words: list[dict], max_words: int = 3) -> list[dict]:
    """Group words into short on-screen captions, never crossing a sentence end or segment."""
    groups, cur = [], []
    for w in words:
        full = cur and len(cur) >= max_words and cur[-1]["text"].lower() not in WEAK_END
        if cur and (full or len(cur) >= max_words + 2 or cur[-1]["segment"] != w["segment"]):
            groups.append(cur)
            cur = []
        cur.append(w)
        if w["text"].endswith((".", "!", "?", ",")):
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return [{"text": " ".join(x["text"] for x in g), "start": g[0]["start"], "end": g[-1]["end"],
             "words": g} for g in groups]


def _srt_time(t: float) -> str:
    ms = int(round(max(0.0, t) * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def write_srt(words: list[dict], path: Path, max_chars: int = 80, max_sec: float = 6.5) -> Path:
    """Closed captions for YouTube from the measured word times: up to two lines of about 42 characters, cut at a
    sentence end, a segment change, or when a cue gets too long (but never leaving 1-2 words of a sentence alone)."""
    def sentence_left(i: int) -> int:
        n = 0
        for w in words[i:]:
            n += 1
            if w["text"].endswith((".", "!", "?")) or w["segment"] != words[i]["segment"]:
                break
        return n

    cues, cur = [], []
    for i, w in enumerate(words):
        if cur:
            text = " ".join(x["text"] for x in cur + [w])
            too_long = len(text) > max_chars or w["end"] - cur[0]["start"] > max_sec
            if cur[-1]["segment"] != w["segment"] or (too_long and (sentence_left(i) > 2 or len(text) > max_chars + 24)):
                cues.append(cur)
                cur = []
        cur.append(w)
        if w["text"].endswith((".", "!", "?")):
            cues.append(cur)
            cur = []
    if cur:
        cues.append(cur)
    out = []
    for i, c in enumerate(cues):
        text = " ".join(x["text"] for x in c)
        if len(text) > max_chars // 2:  # two balanced lines
            def badness(k: int) -> float:
                left = text[:k].rsplit(" ", 1)[-1].lower().strip(",.;:")
                return abs(k - len(text) / 2) + (40 if left in WEAK_END else 0) - (8 if text[k - 1] in ",;:" else 0)
            cut = min((k for k in range(len(text)) if text[k] == " "), key=badness)
            text = text[:cut] + "\n" + text[cut + 1:]
        start_t = c[0]["start"]
        end = max(c[-1]["end"] + 0.2, start_t + 0.6)
        if i + 1 < len(cues):
            end = min(end, cues[i + 1][0]["start"])
        out.append(f"{i + 1}\n{_srt_time(start_t)} --> {_srt_time(end)}\n{text}\n")
    path.write_text("\n".join(out), encoding="utf-8")
    return path
