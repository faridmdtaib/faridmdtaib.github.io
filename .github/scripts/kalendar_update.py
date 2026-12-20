"""
Kemas kini data Kalendar Malaysia secara automatik (dijalankan oleh GitHub Actions setiap hari).

Fail yang ditulis dalam folder kalendar/:
  holidays.json  - cuti umum setiap negeri (perpustakaan Python "holidays", dikemas kini bila JPM umum)
  school.json    - cuti sekolah KPM (dicari oleh Gemini + Google Search, sekali setahun untuk tahun baharu)
  khutbah.json   - khutbah Jumaat JAKIM terkini + ringkasan oleh Gemini
  tazkirah.json  - 5 ayat al-Quran hari ini (api.alquran.cloud), bertukar setiap hari

Rahsia (Secrets) repo: DEEPSEEK_API_KEY atau GEMINI_API_KEY (salah satu; DeepSeek diutamakan jika ada).
Tanpa kedua-duanya, ringkasan khutbah dan cuti sekolah tahun baharu tidak dijana, tetapi bahagian lain tetap berjalan.
"""
import datetime as dt
import io
import json
import os
import re
import sys
import urllib.parse

import holidays
import requests
from pypdf import PdfReader

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "kalendar")
OUT = os.path.abspath(OUT)
UA = {"User-Agent": "Mozilla/5.0 (KalendarMalaysia updater; +https://faridmdtaib.github.io/kalendar/)"}
KEY = os.environ.get("GEMINI_API_KEY", "").strip()
MODEL = os.environ.get("GEMINI_MODEL", "gemini-flash-latest").strip()
DSKEY = os.environ.get("DEEPSEEK_API_KEY", "").strip()
# deepseek-flash = model Flash terkini; deepseek-chat ialah nama lama (sandaran sahaja)
DSMODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-flash").strip()
DS_FALLBACK = ["deepseek-v4-flash", "deepseek-chat"]
HAS_AI = bool(DSKEY or KEY)
FORCE = os.environ.get("FORCE_TEST", "") == "true"
MYT = dt.timezone(dt.timedelta(hours=8))
TODAY = dt.datetime.now(MYT).date()
STATES = ["JHR", "KDH", "KTN", "MLK", "NSN", "PHG", "PRK", "PLS", "PNG", "SBH", "SWK", "SGR", "TRG", "KUL", "PJY", "LBN"]
GRP_A = ["KDH", "KTN", "TRG"]


def log(*a):
    print(*a, flush=True)


def load(name, default):
    try:
        with open(os.path.join(OUT, name), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save(name, data):
    path = os.path.join(OUT, name)
    new = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True)
    old = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
    # Abaikan perubahan yang hanya pada masa "generated"
    strip = lambda s: re.sub(r'"generated": "[^"]*"', "", s)
    if strip(new) == strip(old):
        log(f"  {name}: tiada perubahan")
        return
    with open(path, "w", encoding="utf-8") as f:
        f.write(new)
    log(f"  {name}: dikemas kini")


def gemini(prompt, search=False):
    if not KEY:
        return None
    body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.2}}
    if search:
        body["tools"] = [{"google_search": {}}]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
    r = requests.post(url, params={"key": KEY}, json=body, timeout=180)
    r.raise_for_status()
    parts = r.json()["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts)


def deepseek(prompt, as_json=True):
    body = {"model": DSMODEL, "temperature": 0.2,
            "messages": [{"role": "system", "content": "Anda pembantu yang teliti. Jawab dalam JSON sahaja."},
                         {"role": "user", "content": prompt}]}
    if as_json:
        body["response_format"] = {"type": "json_object"}
    last = None
    for model in [DSMODEL] + [m for m in DS_FALLBACK if m != DSMODEL]:
        body["model"] = model
        r = requests.post("https://api.deepseek.com/chat/completions", json=body, timeout=180,
                          headers={"Authorization": f"Bearer {DSKEY}"})
        if r.ok:
            j = r.json()
            log(f"  (DeepSeek model: {j.get('model', model)})")
            return j["choices"][0]["message"]["content"]
        last = f"{model}: HTTP {r.status_code} {r.text[:200]}"
        log(f"  model {last} — cuba model lain")
    raise RuntimeError(last)


def ask(prompt):
    """Hantar arahan kepada AI yang ada (DeepSeek dahulu, kemudian Gemini)."""
    if DSKEY:
        return deepseek(prompt)
    return gemini(prompt)


def page_text(url):
    """Ambil laman web dan buang tag HTML supaya tinggal teks sahaja."""
    r = requests.get(url, headers=UA, timeout=60)
    if r.status_code != 200:
        return ""
    t = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", r.text)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    t = re.sub(r"&nbsp;|&#160;", " ", t)
    return re.sub(r"\s+", " ", t)[:40000]


def json_from(text):
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    raw = m.group(1) if m else text[text.find("{"): text.rfind("}") + 1] if "{" in text else text[text.find("["): text.rfind("]") + 1]
    return json.loads(raw)


# ---------------------------------------------------------------- cuti umum
def update_holidays():
    log("Cuti umum…")
    years = [TODAY.year - 1, TODAY.year, TODAY.year + 1]
    out = {}
    for s in STATES:
        ms = holidays.Malaysia(subdiv=s, years=years, language="ms_MY")
        en = holidays.Malaysia(subdiv=s, years=years, language="en_US")
        rows = []
        for d in sorted(ms.keys()):
            for name_ms, name_en in zip(ms.get_list(d), en.get_list(d)):
                est = "(anggaran)" in name_ms
                clean = lambda n: re.sub(r"\s*\((anggaran|estimated)\)", "", n).replace(", estimated", "").replace(", anggaran", "")
                rows.append([d.isoformat(), clean(name_ms), clean(name_en), 1 if est else 0])
        out[s] = rows
    save("holidays.json", {"generated": dt.datetime.now(MYT).isoformat(timespec="minutes"),
                           "source": f"python-holidays {holidays.__version__}", "years": years, "states": out})


# ---------------------------------------------------------------- cuti sekolah
def valid_school(rows, year):
    ok_spec = set(STATES) | {"A", "B"}
    good = []
    for r in rows:
        try:
            a, b, name, spec = r[0], r[1], str(r[2]).strip(), str(r[3]).strip()
            da, db = dt.date.fromisoformat(a), dt.date.fromisoformat(b)
        except Exception:
            continue
        if not (dt.date(year, 1, 1) <= da <= db <= dt.date(year, 12, 31)) or (db - da).days > 45:
            continue
        if not all(x in ok_spec for x in spec.split(",")):
            continue
        good.append([a, b, name, spec])
    groups = {g for r in good for g in r[3].split(",")}
    # Mesti ada sekurang-kurangnya cuti penggal untuk kedua-dua kumpulan
    if len(good) < 6 or not ({"A"} & groups or set(GRP_A) & groups) or not ({"B"} & groups):
        return None
    return good


def update_school():
    log("Cuti sekolah…")
    data = load("school.json", {"years": {}})
    years = data.setdefault("years", {})
    targets = [y for y in (TODAY.year, TODAY.year + 1) if str(y) not in years]
    # Takwim tahun depan biasanya diumum Ogos–Oktober; cuba dari Ogos sahaja
    targets = [y for y in targets if y == TODAY.year or TODAY.month >= 8]
    if not targets:
        log("  sudah lengkap")
        return
    if not HAS_AI:
        log("  tiada kunci AI; langkau")
        return
    for y in targets:
        if not KEY:  # DeepSeek: tiada carian web, jadi baca laman yang biasa menyiarkan takwim KPM
            school_from_pages(y, years)
            continue
        prompt = f"""Cari Kalendar Akademik {y} Kementerian Pendidikan Malaysia (KPM) yang RASMI untuk sekolah kerajaan.
Kumpulan A = Kedah, Kelantan, Terengganu. Kumpulan B = negeri lain.
Senaraikan SEMUA tempoh cuti sekolah dalam tahun {y}: cuti penggal, cuti pertengahan tahun, cuti akhir persekolahan,
dan setiap cuti tambahan KPM (perayaan) dengan negeri yang terlibat.
Jika KPM belum mengumumkan kalendar {y}, jawab tepat: {{"found": false}}
Jika ada, jawab HANYA JSON:
{{"found": true, "source": "<url rasmi atau berita>", "rows": [["YYYY-MM-DD","YYYY-MM-DD","Nama cuti","A"|"B"|"KDH,KTN,..."], ...]}}
Gunakan kod negeri: {",".join(STATES)}. Tarikh tamat termasuk hari terakhir cuti. Jangan teka."""
        try:
            res = json_from(gemini(prompt, search=True) or "{}")
        except Exception as e:
            log(f"  {y}: gagal ({e})")
            continue
        if not res.get("found"):
            log(f"  {y}: belum diumumkan")
            continue
        rows = valid_school(res.get("rows", []), y)
        if not rows:
            log(f"  {y}: jawapan tidak lulus semakan; cuba lagi esok")
            continue
        years[str(y)] = {"rows": rows, "source": res.get("source", ""), "by": "gemini+search", "added": TODAY.isoformat()}
        log(f"  {y}: {len(rows)} tempoh ditambah")
    data["generated"] = dt.datetime.now(MYT).isoformat(timespec="minutes")
    save("school.json", data)


MAIN_TERM = re.compile(r"penggal|pertengahan|akhir persekolahan|akhir tahun", re.I)


def expand(rows):
    """Tukar senarai tempoh kepada set (negeri, tarikh) supaya boleh dibandingkan antara sumber."""
    out = set()
    for a, b, _, spec in rows:
        sts = []
        for x in spec.split(","):
            sts += GRP_A if x == "A" else [s for s in STATES if s not in GRP_A] if x == "B" else [x]
        d = dt.date.fromisoformat(a)
        while d <= dt.date.fromisoformat(b):
            out |= {(st, d) for st in sts}
            d += dt.timedelta(days=1)
    return out


def school_from_pages(y, years):
    """Baca beberapa laman; simpan hanya tempoh yang DIPERSETUJUI oleh dua sumber.
    Jika hanya satu sumber berjaya, simpan cuti penggal/pertengahan/akhir sahaja (cuti tambahan diabaikan)."""
    sources = [f"https://ecentral.my/cuti-sekolah-{y}/",
               f"https://www.techarp.com/education/{y}-malaysia-school-calendar/",
               f"https://ecentral.my/tarikh-buka-sekolah-{y}/"]
    found = []
    for url in sources:
        try:
            text = page_text(url)
        except Exception as e:
            log(f"  {y}: {url} gagal ({e})")
            continue
        if str(y) not in text or ("Kumpulan" not in text and "Group" not in text):
            log(f"  {y}: {url} tiada maklumat")
            continue
        prompt = f"""Teks di bawah daripada laman yang memetik Kalendar Akademik {y} KPM.
Kumpulan A = Kedah, Kelantan, Terengganu. Kumpulan B = negeri lain.
Keluarkan SEMUA tempoh cuti sekolah dalam tahun {y} yang dinyatakan dalam teks: cuti penggal, cuti pertengahan tahun,
cuti akhir persekolahan, dan cuti tambahan KPM (dengan negeri terlibat). Untuk cuti tambahan, gunakan TEMPOH CUTI
sebenar (dari hari pertama hingga hari terakhir murid bercuti), bukan tarikh perayaan sahaja.
Hanya guna maklumat dalam teks; jangan teka.
Jika teks bukan kalendar rasmi {y} atau maklumat tidak lengkap, jawab {{"found": false}}.
Jika ada, jawab JSON: {{"found": true, "rows": [["YYYY-MM-DD","YYYY-MM-DD","Nama cuti","A"|"B"|"KDH,KTN,..."], ...]}}
Kod negeri: {",".join(STATES)}. Tarikh tamat termasuk hari terakhir cuti.

TEKS:
{text}"""
        try:
            res = json_from(ask(prompt) or "{}")
        except Exception as e:
            log(f"  {y}: AI gagal ({e})")
            continue
        rows = valid_school(res.get("rows", []), y) if res.get("found") else None
        if rows:
            found.append((url, rows))
            log(f"  {y}: {url} -> {len(rows)} tempoh")
        else:
            log(f"  {y}: {url} tidak lulus semakan")
    if not found:
        log(f"  {y}: belum dijumpai; cuba lagi esok")
        return
    base_url, base = found[0]
    if len(found) >= 2:
        agree = expand(found[0][1]) & expand(found[1][1])
        keep = [r for r in base if expand([r]) <= agree]
        how = "dua sumber bersetuju"
    else:
        keep = [r for r in base if MAIN_TERM.search(r[2])]
        how = "satu sumber; cuti penggal/akhir sahaja"
    if not keep or sum(1 for r in keep if MAIN_TERM.search(r[2])) < 4:
        log(f"  {y}: tidak cukup tempoh yang disahkan; cuba lagi esok")
        return
    years[str(y)] = {"rows": keep, "source": " + ".join(u for u, _ in found[:2]), "by": f"deepseek ({how})", "added": TODAY.isoformat()}
    log(f"  {y}: {len(keep)} tempoh disimpan ({how})")
    dropped = [r for r in base if r not in keep]
    for r in dropped:
        log("    diabaikan:", r)


# ---------------------------------------------------------------- khutbah
BULAN = {m: i + 1 for i, m in enumerate(["JANUARI", "FEBRUARI", "MAC", "APRIL", "MEI", "JUN", "JULAI", "OGOS", "SEPTEMBER", "OKTOBER", "NOVEMBER", "DISEMBER"])}


def update_khutbah():
    log("Khutbah…")
    cur = load("khutbah.json", {})
    base = "https://www.islam.gov.my"
    html = requests.get(base + "/ms/e-khutbah", headers=UA, timeout=60).text
    links = re.findall(r'href="(/ms/e-khutbah/\d+-khutbah-jumaat-[^"]+)"', html)
    if not links:
        log("  tiada pautan khutbah dijumpai")
        return
    page = urllib.parse.urljoin(base, links[0])
    if cur.get("page") == page and cur.get("sum", {}).get("ms") and not FORCE:
        log("  masih khutbah yang sama")
        return
    art = requests.get(page, headers=UA, timeout=60).text
    pdfs = [urllib.parse.urljoin(base, p) for p in re.findall(r'href="([^"]+\.pdf)"', art, re.I)]
    rumi = next((p for p in pdfs if "JAWI" not in p.upper()), None)
    jawi = next((p for p in pdfs if "JAWI" in p.upper()), None)
    t = re.search(r"KHUTBAH JUMAAT\s+(\d{1,2})\s+([A-Z]+)\s+(\d{4})\s*[-–]?\s*([^<\"]+)", art.upper())
    if not t:
        t = re.search(r"khutbah-jumaat-(\d{1,2})-([a-z]+)-(\d{4})-(.+)$", page)
    day, mon, yr, title = t.group(1), t.group(2).upper(), t.group(3), t.group(4)
    title = re.sub(r"[-_]+", " ", title).strip().title()
    date = dt.date(int(yr), BULAN.get(mon, 1), int(day)).isoformat()
    out = {"date": date, "page": page, "pdf": rumi or page, "jawi": jawi or page,
           "title": {"ms": title, "en": title}, "sum": {"ms": "", "en": ""}}
    if rumi and HAS_AI:
        try:
            pdf = requests.get(rumi, headers=UA, timeout=120).content
            text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(pdf)).pages)[:30000]
            prompt = f"""Ini teks khutbah Jumaat JAKIM bertajuk "{title}".
Tulis ringkasan SATU perenggan (90–130 patah perkataan) dalam Bahasa Melayu dengan perkataan sendiri, bukan petikan panjang:
mesej utama, isi penting, dan seruan amalan. Sebut rujukan ayat/hadis secara ringkas jika ada.
Kemudian terjemah ringkasan itu ke Bahasa Inggeris dan beri tajuk dalam Bahasa Inggeris.
Jawab HANYA JSON: {{"ms": "...", "en": "...", "title_en": "..."}}

TEKS:
{text}"""
            res = json_from(ask(prompt))
            out["sum"] = {"ms": res["ms"].strip(), "en": res["en"].strip()}
            out["title"]["en"] = res.get("title_en", title).strip()
        except Exception as e:
            log(f"  ringkasan gagal: {e}")
    out["generated"] = dt.datetime.now(MYT).isoformat(timespec="minutes")
    save("khutbah.json", out)


# ---------------------------------------------------------------- tazkirah
VERSES = ["2:45", "2:152", "2:153", "2:186", "2:201", "2:238", "2:286", "3:8", "3:133", "3:191", "4:103", "7:205",
          "11:114", "13:28", "14:7", "14:40", "17:78", "20:14", "20:132", "23:2", "29:45", "30:17", "33:41",
          "39:53", "40:60", "50:16", "62:10", "65:3", "94:5", "94:6", "2:3", "73:20", "3:200", "16:128", "8:2"]
PRAYERS = ["subuh", "zohor", "asar", "maghrib", "isyak"]


def update_tazkirah():
    log("Tazkirah…")
    cur = load("tazkirah.json", {})
    if cur.get("date") == TODAY.isoformat():
        log("  sudah untuk hari ini")
        return
    start = TODAY.toordinal() * 5
    out = {"date": TODAY.isoformat(), "verses": {}}
    for i, p in enumerate(PRAYERS):
        ref = VERSES[(start + i) % len(VERSES)]
        r = requests.get(f"https://api.alquran.cloud/v1/ayah/{ref}/editions/quran-uthmani,ms.basmeih,en.sahih", timeout=60)
        r.raise_for_status()
        ed = r.json()["data"]
        out["verses"][p] = {"ar": ed[0]["text"], "ms": ed[1]["text"], "en": ed[2]["text"],
                            "ref": f'{ed[0]["surah"]["englishName"]} · {ref}'}
    out["generated"] = dt.datetime.now(MYT).isoformat(timespec="minutes")
    save("tazkirah.json", out)


def test_school():
    """Ujian sahaja: cuba keluarkan cuti sekolah tahun ini dari laman sumber, tanpa menyimpan."""
    log("UJIAN cuti sekolah (tidak disimpan)…")
    tmp = {}
    school_from_pages(TODAY.year + (1 if TODAY.month == 12 else 0), tmp)
    for y, v in tmp.items():
        for r in v["rows"]:
            log("   ", r)


if __name__ == "__main__":
    log(f"AI: {'DeepSeek' if DSKEY else 'Gemini' if KEY else 'tiada'}")
    if FORCE:
        try:
            test_school()
        except Exception as e:
            log(f"  RALAT ujian: {e}")
    failed = 0
    for job in (update_holidays, update_school, update_khutbah, update_tazkirah):
        try:
            job()
        except Exception as e:  # satu bahagian gagal tidak menghentikan yang lain
            failed += 1
            log(f"  RALAT dalam {job.__name__}: {e}")
    sys.exit(1 if failed == 4 else 0)
