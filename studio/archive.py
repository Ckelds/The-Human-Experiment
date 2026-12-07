"""Archive media and the licence register.

Every photo, film, document scan and music track used in a video is an *asset* in `assets/registry.json`, with where
it came from (source page and the original holding institution), who made it, when and where it was made, what
licence it is under and the evidence for that, and a status:

  ok       the licence data matched a rule below (public domain in the US, CC0 or CC BY) — usable, with the credit
  review   public domain only under another country's rules, an unusual tag, or a warning such as personality
           rights: a human looks at it and runs `archive approve <id>` (or `archive block <id>`)
  approved a human approved it (with a note saying why)
  blocked  not usable (NC, ND, SA, fair use, no licence, ...)

Rendering refuses an episode that uses any asset that is not `ok` or `approved` (studio/hx.py check()).
Share-alike (CC BY-SA) is blocked on purpose: put in a video it can require the whole video to carry the same licence.

The media themselves are cached in assets/media/ (not in git); the register keeps the URL and a SHA-256 so the exact
file can be fetched again and checked.

Sources: Wikimedia Commons (structured licence data through its API; most US archive material there comes from the
Library of Congress, NARA, NASA or the Smithsonian and names that source), plus files added by hand with `archive add`.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import re
import shutil
import subprocess
import time
import urllib.parse
from pathlib import Path

import requests

from .config import ROOT, read_json, write_json

ASSETS = ROOT / "assets"
REGISTRY = ASSETS / "registry.json"
MEDIA = ASSETS / "media"
COMMONS = "https://commons.wikimedia.org/w/api.php"
HEADERS = {"User-Agent": "human-experiment-studio/0.1 (archive research; contact via repository)"}
BROWSER = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}

# Licence tags (Commons templates) that mean "public domain in the United States" for our purposes.
US_PD = re.compile(r"^(PD-(US|USGov|old|1923|1996|Art|scan|LOC|Pre1978|expired|no notice|not renewed|anon|author|"
                   r"self|text|shape|ineligible|because)|CC-zero|CC0|Cc-zero|PD-NASA|PD-USGov-.+|PD-US-.+|PD-old-.+)",
                   re.I)
OTHER_PD = re.compile(r"^PD-", re.I)
FOREIGN_BASED = re.compile(r"^PD-(US-1996|1996|US-URAA|URAA)", re.I)
CC_BY = re.compile(r"^cc-by-\d", re.I)
BLOCK = re.compile(r"(-nc|-nd|-sa|noncommercial|non-commercial|no deriv|share ?alike|fair ?use|GFDL|copyright|"
                   r"all rights reserved)", re.I)
WARN = re.compile(r"^(Personality rights|Trademarked|Insignia|Non-free|Copyright by|Restrictions?|Military "
                  r"insignia|De minimis|Wikimedia-screenshot|Watermark|Retouched)", re.I)


def _api(**params) -> dict:
    params.setdefault("format", "json")
    for i in range(5):
        try:
            r = requests.get(COMMONS, params=params, headers=HEADERS, timeout=40)
            if r.status_code == 429:
                time.sleep(5 + 5 * i)
                continue
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError):
            time.sleep(3 + 3 * i)
    raise RuntimeError(f"Commons API failed: {params}")


def _clean(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", str(s) if s is not None else "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def registry() -> dict:
    return read_json(REGISTRY) if REGISTRY.exists() else {"assets": {}}


def save(reg: dict) -> None:
    reg["assets"] = dict(sorted(reg["assets"].items()))
    write_json(REGISTRY, reg)


# ------------------------------------------------------------------ search

def search(query: str, kind: str = "any", limit: int = 30) -> list[dict]:
    """Search Commons files. kind: photo, film or any. Returns title, size, mime, licence and a short description."""
    q = query + (" filetype:video" if kind == "film" else " filetype:bitmap" if kind == "photo" else "")
    r = _api(action="query", generator="search", gsrsearch=q, gsrnamespace=6, gsrlimit=limit,
             prop="imageinfo", iiprop="size|mime|extmetadata|url",
             iiextmetadatafilter="LicenseShortName|ImageDescription|DateTimeOriginal|Artist|Credit")
    out = []
    for p in sorted((r.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 0)):
        ii = (p.get("imageinfo") or [{}])[0]
        m = ii.get("extmetadata", {})
        out.append({"title": p["title"], "w": ii.get("width"), "h": ii.get("height"), "mime": ii.get("mime"),
                    "duration": ii.get("duration"), "license": _clean(m.get("LicenseShortName", {}).get("value", "")),
                    "date": _clean(m.get("DateTimeOriginal", {}).get("value", ""))[:40],
                    "desc": _clean(m.get("ImageDescription", {}).get("value", ""))[:160]})
    return out


def category(name: str, limit: int = 500) -> list[str]:
    r = _api(action="query", list="categorymembers", cmtitle="Category:" + name, cmlimit=limit, cmtype="file")
    return [m["title"] for m in r["query"]["categorymembers"]]


# ------------------------------------------------------------------ licence

def _templates(title: str) -> list[str]:
    """The licence and warning templates on the file page (from its wikitext)."""
    r = _api(action="query", prop="revisions", rvprop="content", rvslots="main", titles=title)
    page = next(iter(r["query"]["pages"].values()))
    text = page["revisions"][0]["slots"]["main"]["*"]
    names = [t.strip() for t in re.findall(r"\{\{\s*([^{}|]+?)\s*(?:\||\}\})", text)]
    # PD-Art / PD-scan only say "a faithful reproduction"; the licence is in their parameters
    # ({{PD-Art|PD-anon-expired}}, {{PD-scan-two|1=PD-France|3=PD-anon-expired}}), so judge those instead.
    wrapped = []
    for m in re.finditer(r"\{\{\s*(PD-(?:Art|scan)[^{}|]*)\|([^{}]*)\}\}", text, re.I):
        params = [p.split("=", 1)[-1].strip() for p in m.group(2).split("|")]
        params = [p for p in params if re.match(r"(PD-|CC)", p, re.I)]
        if params:
            wrapped += params
            names = [n for n in names if n != m.group(1).strip()]
    # {{self|cc-zero}} / {{self|cc-by-4.0|GFDL}}: the uploader's own licences are parameters of "self"
    for m in re.finditer(r"\{\{\s*self\s*\|([^{}]*)\}\}", text, re.I):
        wrapped += [p.strip() for p in m.group(1).split("|") if p.strip() and "=" not in p]
    return names + wrapped


def classify(license_short: str, templates: list[str]) -> tuple[str, str, str]:
    """(status, licence_code, reason) from the Commons licence name and the page's licence templates.

    A file can carry several tags (e.g. PD for the photo and CC BY-SA for the scan); a US public-domain tag or a plain
    CC BY wins over a restrictive one. A tag that rests on foreign law (PD-US-1996, PD-Canada, PD-Italy ...) or a
    warning template (personality rights, trademark, insignia) needs a human."""
    lic = license_short.strip()
    warns = [t for t in templates if WARN.match(t)]
    warn_txt = f"; warnings to check: {', '.join(warns)}" if warns else ""
    us_pd = [t for t in templates if US_PD.match(t) and not FOREIGN_BASED.match(t)]
    foreign = [t for t in templates if FOREIGN_BASED.match(t) or (OTHER_PD.match(t) and not US_PD.match(t))]
    cc_by = [t for t in templates if CC_BY.match(t)]
    if us_pd:
        code = "cc0" if any(re.match(r"(cc-zero|cc0)", t, re.I) for t in us_pd) else "pd"
        return ("review" if warns else "ok"), code, "public domain in the US: " + ", ".join(us_pd) + warn_txt
    if foreign:  # before CC BY: a CC licence next to a foreign PD tag is usually only for the scan
        return "review", "pd-other", (f"public domain under {', '.join(foreign)}: check that it is also free in the US "
                                      f"and the EU, and that no estate still licenses it{warn_txt}")
    if cc_by:
        return ("review" if warns else "ok"), "cc-by", f"{lic or cc_by[0]} (attribution required){warn_txt}"
    blocked = [t for t in templates if t.lower().startswith("cc-") or BLOCK.search(t)]
    return "blocked", "restricted" if blocked or BLOCK.search(lic) else "unknown", \
        f"no usable licence (licence '{lic}', tags {blocked or 'none'})"


# Wikimedia serves thumbnails only in standard widths and rate-limits full-size originals hard (HTTP 429), so
# photos are fetched as the largest standard thumbnail that is not wider than the original.
THUMB_STEPS = (3840, 1920, 1280, 960, 500)


def thumb_url(title: str, width: int) -> str | None:
    step = next((w for w in THUMB_STEPS if w < width), None)  # equal width returns the original (rate-limited)
    if not step:
        return None
    r = _api(action="query", titles=title, prop="imageinfo", iiprop="url", iiurlwidth=step)
    ii = next(iter(r["query"]["pages"].values()))["imageinfo"][0]
    return ii.get("thumburl")


def _iso_date(raw: str) -> str:
    m = re.search(r"(1[5-9]\d\d|20\d\d)(?:-(\d\d))?(?:-(\d\d))?", raw or "")
    return "-".join(x for x in m.groups() if x) if m else ""


def lookup(title: str) -> dict:
    """Everything the register needs about one Commons file."""
    title = title if title.startswith("File:") else "File:" + title
    r = _api(action="query", titles=title, prop="imageinfo", iiprop="url|size|mime|sha1|extmetadata")
    page = next(iter(r["query"]["pages"].values()))
    if "missing" in page or not page.get("imageinfo"):
        raise SystemExit(f"Not on Commons: {title}")
    ii = page["imageinfo"][0]
    if (ii.get("mime") or "").startswith("image/"):
        ii["thumburl"] = thumb_url(page["title"], ii.get("width") or 0) or ii.get("url")
    m = {k: _clean(v.get("value", "")) for k, v in ii.get("extmetadata", {}).items()}
    templates = _templates(page["title"])
    status, code, reason = classify(m.get("LicenseShortName", ""), templates)
    mime = ii.get("mime", "")
    kind = "film" if mime.startswith("video/") else "audio" if mime.startswith("audio/") else "photo"
    return {
        "kind": kind, "title": page["title"][5:],
        "source_page": ii.get("descriptionurl"), "file_url": ii.get("url"),
        "download_url": ii.get("thumburl") if kind == "photo" and ii.get("thumburl") else ii.get("url"),
        "mime": mime, "width": ii.get("width"), "height": ii.get("height"), "duration": ii.get("duration"),
        "commons_sha1": ii.get("sha1"),
        "license": m.get("LicenseShortName", ""), "license_code": code, "license_url": m.get("LicenseUrl", ""),
        "license_tags": [t for t in templates if US_PD.match(t) or OTHER_PD.match(t) or t.lower().startswith("cc-")],
        "author": m.get("Artist", "")[:200], "credit": m.get("Credit", "")[:300],
        "description": m.get("ImageDescription", "")[:600], "date_raw": m.get("DateTimeOriginal", "")[:80],
        "date": _iso_date(m.get("DateTimeOriginal", "")),
        "status": status, "status_reason": reason, "checked": dt.date.today().isoformat(),
    }


ORIGINS = [("Library of Congress", r"Library of Congress|loc\.gov|LCCN"), ("NASA", r"\bNASA\b|nasa\.gov"),
           ("U.S. National Archives", r"National Archives|NARA|archives\.gov"),
           ("Smithsonian National Air and Space Museum", r"Air and Space|NASM|airandspace"),
           ("Smithsonian Institution", r"Smithsonian"), ("San Diego Air and Space Museum", r"San Diego Air"),
           ("U.S. Air Force", r"Air Force|af\.mil"), ("Bibliothèque nationale de France", r"Gallica|BnF|bnf\.fr")]


def origin(info: dict) -> str:
    text = " ".join([info.get("credit", ""), info.get("description", ""), info.get("author", "")])
    return next((name for name, pat in ORIGINS if re.search(pat, text)), "")


def add_commons(asset_id: str, title: str, *, date: str = "", place: str = "", depicts: str = "", note: str = "",
                force: bool = False) -> dict:
    """Look the file up, classify its licence and put it in the register (date/place/depicts are what the video's
    on-screen label says, so they must be right: check them against the source page)."""
    reg = registry()
    if asset_id in reg["assets"] and not force:
        return reg["assets"][asset_id]
    info = lookup(title)
    info["origin"] = origin(info)
    if info["status"] == "ok" and re.search(r"youtube\.com|youtu\.be|vimeo\.com", info["credit"] + info["description"]):
        # a compilation re-uploaded from a video site: the PD claim covers the old footage, not necessarily the edit,
        # music or narration someone added
        info["status"], info["status_reason"] = "review", info["status_reason"] + "; taken from a video site: check " \
                                                                                  "that nothing in it is newer work"
    info.update({k: v for k, v in {"date": date, "place": place, "depicts": depicts, "notes": note}.items() if v})
    _agency_older_than_work(info)
    reg["assets"][asset_id] = info
    save(reg)
    return info


# A federal agency's PD tag only covers work its own staff made. Archive photos older than the agency (NASA hands
# out its predecessors' and donors' photos, e.g. Esther Goddard's) are not its work: a human checks those.
AGENCY_FOUNDED = {"NASA": 1958}


def _agency_older_than_work(info: dict) -> None:
    if info.get("status") != "ok":
        return
    basis = re.findall(r"PD-[\w-]+", info.get("status_reason", ""))
    agencies = [ag for ag in AGENCY_FOUNDED if any(re.fullmatch(rf"PD-(USGov-)?{ag}", b, re.I) for b in basis)]
    if not agencies or any(not re.match(r"PD-(USGov-)?(NASA)$", b, re.I) for b in basis):
        return  # another US PD basis (expired, published before 1931, ...) also applies
    years = [int(y) for y in re.findall(r"\b(1[89]\d\d|20\d\d)\b", f"{info.get('date', '')} {info.get('date_raw', '')}")]
    founded = min(AGENCY_FOUNDED[a] for a in agencies)
    if not years:
        info["status"] = "review"
        info["status_reason"] += f"; no date: check that the photo is {'/'.join(agencies)}'s own work"
    elif min(years) < founded:
        info["status"] = "review"
        info["status_reason"] += (f"; the photo ({min(years)}) is older than {'/'.join(agencies)} ({founded}), so it is "
                                  "not the agency's own work: check who took it and whether it was published before "
                                  "1931 or never renewed")


IA_US_GOV = re.compile(r"National Archives|NARA|U\.?S\.? (Army|Navy|Air Force|Department|Dept)|Department of|"
                       r"United States (Army|Navy|Government)", re.I)


def add_archive_org(asset_id: str, identifier: str, file_name: str, *, date: str = "", place: str = "",
                    depicts: str = "", note: str = "", force: bool = False) -> dict:
    """A film or photo from the Internet Archive. Its licence field is set by whoever uploaded it, so it only counts
    as ok when it is a public-domain mark or CC0 AND the item says it is U.S. government work (e.g. a NARA copy of an
    Army film). Anything else is 'review'."""
    reg = registry()
    if asset_id in reg["assets"] and not force:
        return reg["assets"][asset_id]
    r = requests.get(f"https://archive.org/metadata/{identifier}", headers=HEADERS, timeout=60)
    r.raise_for_status()
    meta = r.json()
    md = meta["metadata"]
    f = next((x for x in meta["files"] if x["name"] == file_name), None)
    if not f:
        raise SystemExit(f"{file_name} is not in archive.org item {identifier}")
    text = " ".join(_clean(md.get(k, "")) for k in ("creator", "description", "source", "contributor", "title"))
    lic_url = md.get("licenseurl", "")
    pd_mark = "publicdomain/mark" in lic_url or "publicdomain/zero" in lic_url
    gov = bool(IA_US_GOV.search(text))
    status = "ok" if pd_mark and gov else "review"
    mime = {"mp4": "video/mp4", "ogv": "video/ogg", "jpg": "image/jpeg", "png": "image/png"}.get(
        file_name.rsplit(".", 1)[-1].lower(), "")
    url = f"https://archive.org/download/{identifier}/{urllib.parse.quote(file_name)}"
    info = {"kind": "film" if mime.startswith("video/") else "photo", "title": _clean(md.get("title", identifier)),
            "source_page": f"https://archive.org/details/{identifier}", "file_url": url, "download_url": url,
            "mime": mime, "width": int(f.get("width", 0) or 0) or None, "height": int(f.get("height", 0) or 0) or None,
            "duration": float(f["length"]) if str(f.get("length", "")).replace(".", "").isdigit() else None,
            "ia_md5": f.get("md5"),
            "license": "Public Domain Mark" if "mark" in lic_url else "CC0" if "zero" in lic_url else lic_url,
            "license_code": "pd" if "mark" in lic_url else "cc0" if "zero" in lic_url else "unknown",
            "license_url": lic_url, "license_tags": [],
            "author": _clean(md.get("creator", ""))[:200], "credit": _clean(md.get("source", ""))[:300],
            "description": _clean(md.get("description", ""))[:600], "date_raw": _clean(md.get("date", ""))[:80],
            "date": _iso_date(_clean(md.get("date", ""))), "status": status,
            "status_reason": ("public-domain mark on a U.S. government work" if status == "ok" else
                              f"archive.org licence '{lic_url or 'none'}', U.S. government work: {gov}; check it"),
            "checked": dt.date.today().isoformat()}
    info["origin"] = origin(info) or "Internet Archive"
    info.update({k: v for k, v in {"date": date, "place": place, "depicts": depicts, "notes": note}.items() if v})
    _agency_older_than_work(info)
    reg["assets"][asset_id] = info
    save(reg)
    return info


# A federal agency's PD tag only covers work its own staff made. Archive photos older than the agency (NASA hands
# out its predecessors' and donors' photos, e.g. Esther Goddard's) are not its work: a human checks those.
AGENCY_FOUNDED = {"NASA": 1958}


def _agency_older_than_work(info: dict) -> None:
    if info.get("status") != "ok":
        return
    basis = re.findall(r"PD-[\w-]+", info.get("status_reason", ""))
    agencies = [ag for ag in AGENCY_FOUNDED if any(re.fullmatch(rf"PD-(USGov-)?{ag}", b, re.I) for b in basis)]
    if not agencies or any(not re.match(r"PD-(USGov-)?(NASA)$", b, re.I) for b in basis):
        return  # another US PD basis (expired, published before 1931, ...) also applies
    years = [int(y) for y in re.findall(r"\b(1[89]\d\d|20\d\d)\b", f"{info.get('date', '')} {info.get('date_raw', '')}")]
    founded = min(AGENCY_FOUNDED[a] for a in agencies)
    if not years:
        info["status"] = "review"
        info["status_reason"] += f"; no date: check that the photo is {'/'.join(agencies)}'s own work"
    elif min(years) < founded:
        info["status"] = "review"
        info["status_reason"] += (f"; the photo ({min(years)}) is older than {'/'.join(agencies)} ({founded}), so it is "
                                  "not the agency's own work: check who took it and whether it was published before "
                                  "1931 or never renewed")


def add_loc(asset_id: str, item_id: str, *, date: str = "", place: str = "", depicts: str = "", note: str = "",
            force: bool = False) -> dict:
    """A photo from the Library of Congress Prints & Photographs catalogue (loc.gov/pictures/item/<id>), downloaded at
    its full-size scan. ok only when LOC's own rights field says "No known restrictions" and the photo is older than
    1931 (published or not, its author died long ago for the collections used here); anything else is 'review'."""
    reg = registry()
    if asset_id in reg["assets"] and not force:
        return reg["assets"][asset_id]
    page = f"https://www.loc.gov/pictures/item/{item_id}/"
    r = requests.get(page, params={"fo": "json"}, headers=HEADERS, timeout=60)
    r.raise_for_status()
    d = r.json()
    it = d.get("item", d)
    res = (d.get("resources") or [{}])[0]
    url = res.get("larger") or res.get("large")
    rights = _clean(it.get("rights_information", ""))
    made = _clean(it.get("created_published_date", ""))
    year = int(_iso_date(made)[:4]) if _iso_date(made) else 9999
    ok = "no known restrictions" in rights.lower() and year < 1931
    info = {"kind": "photo", "title": _clean(it.get("title", "")).strip("[]"), "source_page": page,
            "file_url": url, "download_url": url, "mime": "image/tiff" if url.endswith(".tif") else "image/jpeg",
            "width": None, "height": None, "loc_call_number": _clean(it.get("call_number", "")),
            "loc_reproduction": _clean(it.get("reproduction_number", ""))[:120],
            "license": "No known restrictions (Library of Congress)", "license_code": "pd", "license_url": "",
            "license_tags": [rights], "author": _clean(it.get("creator") or "") or "Wright brothers (attributed)",
            "credit": "Library of Congress, Prints & Photographs Division", "description": "",
            "date_raw": made, "date": _iso_date(made), "origin": "Library of Congress",
            "status": "ok" if ok else "review",
            "status_reason": (f"LOC rights: '{rights}', made {made}" if ok else
                              f"LOC rights '{rights or 'none'}', made {made or '?'}: check"),
            "checked": dt.date.today().isoformat()}
    info.update({k: v for k, v in {"date": date, "place": place, "depicts": depicts, "notes": note}.items() if v})
    _agency_older_than_work(info)
    reg["assets"][asset_id] = info
    save(reg)
    return info


# A federal agency's PD tag only covers work its own staff made. Archive photos older than the agency (NASA hands
# out its predecessors' and donors' photos, e.g. Esther Goddard's) are not its work: a human checks those.
AGENCY_FOUNDED = {"NASA": 1958}


def _agency_older_than_work(info: dict) -> None:
    if info.get("status") != "ok":
        return
    basis = re.findall(r"PD-[\w-]+", info.get("status_reason", ""))
    agencies = [ag for ag in AGENCY_FOUNDED if any(re.fullmatch(rf"PD-(USGov-)?{ag}", b, re.I) for b in basis)]
    if not agencies or any(not re.match(r"PD-(USGov-)?(NASA)$", b, re.I) for b in basis):
        return  # another US PD basis (expired, published before 1931, ...) also applies
    years = [int(y) for y in re.findall(r"\b(1[89]\d\d|20\d\d)\b", f"{info.get('date', '')} {info.get('date_raw', '')}")]
    founded = min(AGENCY_FOUNDED[a] for a in agencies)
    if not years:
        info["status"] = "review"
        info["status_reason"] += f"; no date: check that the photo is {'/'.join(agencies)}'s own work"
    elif min(years) < founded:
        info["status"] = "review"
        info["status_reason"] += (f"; the photo ({min(years)}) is older than {'/'.join(agencies)} ({founded}), so it is "
                                  "not the agency's own work: check who took it and whether it was published before "
                                  "1931 or never renewed")


def add_manual(asset_id: str, *, kind: str, title: str, source_page: str, file_url: str, license: str,
               license_code: str, license_url: str, author: str, credit: str, date: str = "", place: str = "",
               depicts: str = "", note: str = "") -> dict:
    """A file from outside Commons (e.g. a CC BY music track). Always 'review' until a human approves it."""
    reg = registry()
    reg["assets"][asset_id] = {"kind": kind, "title": title, "source_page": source_page, "file_url": file_url,
                               "download_url": file_url, "license": license, "license_code": license_code,
                               "license_url": license_url, "author": author, "credit": credit, "date": date,
                               "place": place, "depicts": depicts, "notes": note, "origin": "",
                               "status": "review", "status_reason": "added by hand: check the source page",
                               "checked": dt.date.today().isoformat()}
    save(reg)
    return reg["assets"][asset_id]


def add_illustration(asset_id: str, path: str, *, depicts: str, made_with: str, note: str = "") -> dict:
    """An AI-generated illustration kept in the repo (assets/references/...). It is never presented as a historical
    record: the video labels it "AI-generated illustration" on screen. Always 'review' until the owner approves it."""
    reg = registry()
    reg["assets"][asset_id] = {"kind": "photo", "ai": True, "title": Path(path).name, "source_page": "",
                               "file_url": f"repo:{path}", "download_url": f"repo:{path}",
                               "license": "owner's AI output", "license_code": "owner-ai",
                               "license_url": "", "author": "The owner (AI image generation)", "credit": made_with,
                               "date": "", "place": "", "depicts": depicts, "notes": note, "origin": "",
                               "status": "review", "status_reason": "AI illustration supplied by the owner: the owner "
                               "confirms the rights and that it may appear, labelled, in videos",
                               "checked": dt.date.today().isoformat()}
    save(reg)
    return reg["assets"][asset_id]


def set_status(asset_id: str, status: str, note: str) -> None:
    reg = registry()
    a = reg["assets"][asset_id]
    a["status"], a["status_reason"] = status, f"{note} (by a human, {dt.date.today().isoformat()})"
    save(reg)


# ------------------------------------------------------------------ files

def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def local_path(asset_id: str, a: dict) -> Path:
    ext = {"photo": ".jpg", "film": ".mp4", "audio": ".mp3", "music": ".mp3"}.get(a["kind"], "")
    return MEDIA / f"{asset_id}{ext}"


def fetch(asset_id: str) -> Path:
    """Download (once) into assets/media/: photos as a JPEG up to 3200 px wide, films as H.264 MP4 without sound,
    music as MP3. Records the SHA-256 of the downloaded original."""
    reg = registry()
    a = reg["assets"][asset_id]
    out = local_path(asset_id, a)
    if out.exists() and out.stat().st_size > 0:
        return out
    MEDIA.mkdir(parents=True, exist_ok=True)
    raw = MEDIA / f"{asset_id}.download"
    if a["download_url"].startswith("repo:"):  # a file kept in this repo (the owner's AI illustrations)
        shutil.copy(ROOT / a["download_url"][5:], raw)
        return _finish(asset_id, a, raw, out, reg)
    # Wikimedia asks for a descriptive User-Agent; some music sites only answer a browser one
    headers = HEADERS if re.search(r"wikimedia\.org|archive\.org|loc\.gov", a["download_url"]) else BROWSER
    # a photo smaller than the 1920 step: the original is better than a smaller thumbnail, if Wikimedia lets us have it
    urls = [a["download_url"]]  # Commons originals are refused (429) to scripts: only standard thumbnails
    r = None
    for url in (re.sub(r"\?utm_.*$", "", u) for u in urls):
        for attempt in range(4):  # upload.wikimedia.org answers 429 to full-size files: back off, then fall back
            r = requests.get(url, headers=headers, timeout=300, stream=True)
            if r.status_code != 429:
                break
            r.close()
            time.sleep(15 * (attempt + 1))
        if r.status_code == 200:
            a["downloaded_from"] = url
            break
    with r:
        r.raise_for_status()
        with raw.open("wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    return _finish(asset_id, a, raw, out, reg)


def _finish(asset_id: str, a: dict, raw: Path, out: Path, reg: dict) -> Path:
    a["sha256"] = _sha256(raw)
    if a["kind"] == "photo":
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-vf",
                        "scale='min(3200,iw)':-2", "-q:v", "2", str(out)], check=True)
    elif a["kind"] == "film":
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-an", "-c:v", "libx264", "-crf", "16",
                        "-preset", "medium", "-pix_fmt", "yuv420p", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                        "-movflags", "+faststart", str(out)], check=True)
    else:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-c:a", "libmp3lame", "-q:a", "2",
                        str(out)], check=True)
    raw.unlink()
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json",
                                       str(out)], capture_output=True, text=True, check=True).stdout)
    v = next((s for s in probe["streams"] if s["codec_type"] == "video"), None)
    if v:
        a["px"] = [int(v["width"]), int(v["height"])]
    if a["kind"] in ("film", "audio", "music"):
        a["seconds"] = round(float(probe["format"]["duration"]), 2)
    save(reg)
    return out


# ------------------------------------------------------------------ credits

def clean_author(raw: str) -> str:
    """Commons author fields are messy ("Unknown author Unknown author", footnote marks, long notes)."""
    who = re.sub(r"\[\d+\]\s*,?\s*", "", raw)
    who = re.sub(r"\b(Unknown author)( \1)+", r"\1", who, flags=re.I)
    who = re.sub(r"\s*\(.*?\)", "", who)
    who = re.split(r"\. (?=Most likely|Probably)", who)[0]
    who = re.sub(r"\s+", " ", who).strip(" .,;")
    if re.fullmatch(r"(unknown( author)?|unattributed|photograph: unknown)", who, re.I):
        return "unknown photographer"
    return who[:80].rsplit(" ", 1)[0] if len(who) > 80 else who


def short_credit(a: dict) -> str:
    """A compact line for public-domain and CC0 files, which need no attribution by law (we credit anyway)."""
    lic = {"pd": "public domain", "cc0": "CC0"}[a["license_code"]]
    where = a.get("origin") or "Wikimedia Commons"
    return f"{a.get('depicts') or a['title']} ({where}, {lic})"


def credit_line(a: dict) -> str:
    """One line for the video description: what, who, where from, licence, and what we changed."""
    who = clean_author(a.get("author") or "")
    src = a.get("origin") or ""
    if a["kind"] == "music":
        return a["credit"]  # the exact wording the composer asks for
    lic = {"pd": "Public domain", "cc0": "CC0", "cc-by": a.get("license") or "CC BY"}.get(a["license_code"],
                                                                                       a.get("license", ""))
    parts = [a.get("depicts") or a["title"], who, src, lic + (f" ({a['license_url']})" if a["license_code"] == "cc-by"
                                                               and a.get("license_url") else "")]
    line = " · ".join(p for p in parts if p)
    if a["kind"] in ("photo", "film"):
        line += " · changes: cropped, graded, slow zoom"
    return f"{line} · {a['source_page']}"
