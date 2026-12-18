#!/usr/bin/env python3
"""P52 pipeline: messy SAMPLE knowledge base -> AI-ready corpus.

Steps (docs/method.md is the spec):
  ingest -> clean/normalise -> PII redaction (counts by type)
  -> drop empty/stub -> drop stale older versions
  -> exact dedupe (SHA-256 of normalised text)
  -> near dedupe (word 3-gram shingle Jaccard >= 0.80, union-find)
  -> metadata repair (language detection, category inference;
     owner is never invented) + completeness scoring
  -> chunking (80 whitespace tokens, 20 overlap, full metadata)
  -> document/cluster-level train/dev/test split (leakage-checked)
  -> labelled eval set (templated questions) + plain BM25
     baseline (hit@1 / hit@5 / MRR). No embedding model and no
     LLM is run anywhere in this pack; BM25 is a lexical floor,
     not a claim about any real AI system.
  -> before/after readiness score (defined rubric, method.md)

All data is SAMPLE: Gujranwala HomeCart Online is fictional and
every planted email/phone/CNIC-like/order id is invented.

Run: python3 src/analysis.py
"""
import csv
import hashlib
import html
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "outputs"
SEED = 52
NEAR_THRESHOLD = 0.80
SHINGLE_N = 3
CHUNK_TOKENS = 80
CHUNK_OVERLAP = 20
MIN_TOKENS = 8
METADATA_FIELDS = ["category", "language", "owner",
                   "source_type", "updated_at"]

# Order matters: CNIC before phone/order. Variants covered
# (regression-tested in checks.py): CNIC with dashes, spaces or
# no separators; email plus-addressing and (at)/(dot) obfuscation;
# PK mobile as 03xx-1234567, 0321-123 4567, (0321) 1234567,
# 0321.1234567, +92/0092/92-prefixed and bare 3xx form; PK
# landline 042-35781234 / +92 42 ...; order id ORD-123456,
# ord-123456, ORD123456, ORD 123456. Digit-boundary guards stop
# partial matches inside longer numbers (103211234567 is not a
# phone). Eastern-Arabic/Urdu digits are transliterated in
# clean_text first, so ۰۳۲۱... is caught too.
PII_PATTERNS = [
    ("cnic", re.compile(r"(?<!\d)\d{5}[- ]?\d{7}[- ]?\d(?!\w)"),
     "[CNIC]"),
    ("email", re.compile(
        r"(?<![\w.+-])[\w.+-]+@[\w-]+\.[\w.-]*[\w](?![\w-])"),
     "[EMAIL]"),
    ("email", re.compile(
        r"(?<![\w.+-])[\w.+-]+\s*(?:\(at\)|\[at\])\s*[\w-]+"
        r"(?:\s*(?:\(dot\)|\[dot\]|\.)\s*[\w-]+)+", re.I),
     "[EMAIL]"),
    ("phone", re.compile(
        r"(?<!\d)(?:(?:\+92|0092|92)[\s.\-]?\(?|\(?0?)"
        r"(3\d{2})\)?[\s.\-]?\d{3}[\s.\-]?\d{4}(?!\w)"),
     "[PHONE]"),
    ("phone", re.compile(
        r"(?<!\d)(?:(?:\+92|0092)[\s.\-]?(?:2[1-9]|[3-9]\d)"
        r"[\s.\-]?\d{7,8}"
        r"|0(?:2[1-9]|[3-9]\d)[\- ]\d{7,8})(?!\w)"),
     "[PHONE]"),
    ("order_id", re.compile(
        r"(?<![A-Za-z0-9])ORD[- ]?\d{5,}(?!\d)", re.I),
     "[ORDER_ID]"),
]
# Near-duplicate pairs below the 0.80 dedupe threshold can still
# leak across a train/test split; pairs at/above this similarity
# are forced into the same split (see split step).
LEAKAGE_GUARD_SIM = 0.70
PLACEHOLDERS = {p for _, _, p in PII_PATTERNS}

CATEGORY_KEYWORDS = {
    "Delivery": ["delivery", "courier", "dispatch", "shipping",
                 "ترسیل"],
    "Returns & Refunds": ["return", "refund", "exchange",
                          "wapas", "واپس"],
    "Payments": ["payment", "instalment", "jazzcash", "easypaisa",
                 "bank transfer", "ادائیگی"],
    "Warranty": ["warranty", "guarantee", "service centre",
                 "وارنٹی"],
    "Account & Login": ["login", "password", "account", "otp",
                        "verification code"],
    "Product Care": ["cleaning", "maintenance", "filter",
                     "care tips"],
    "Orders & Tracking": ["tracking", "order status", "cancel",
                          "split shipment"],
    "Promotions": ["voucher", "promotion", "discount", "coupon",
                   "sale prices"],
}
ROMAN_URDU_WORDS = {"hai", "hain", "ke", "ki", "ka", "mein",
                    "aap", "nahi", "kya", "aur", "par", "se",
                    "wala", "wali", "chahiye", "karein", "hota",
                    "hoti", "jaye", "milega", "din", "mahine"}
TOKEN_RE = re.compile(r"[A-Za-z0-9\u0600-\u06FF]+")


# ---------- cleaning / redaction / detection (unit-tested) ------
_EASTERN_DIGITS = {ord(a) + i: str(i)
                   for a in ("\u0660", "\u06f0") for i in range(10)}


def clean_text(text):
    """Normalise one raw body: entities, HTML, mojibake, space.

    Real tags are stripped BEFORE entity unescaping, so literal
    text written as &lt;b&gt; survives as "<b>" instead of being
    eaten as markup; script/style blocks are removed whole so
    their code never reaches the corpus. Eastern-Arabic/Urdu
    digits become ASCII (so PII regexes see them), bidi-control
    and zero-width characters are dropped, but ZWNJ/ZWJ are kept
    -- they are meaningful in Urdu script.
    """
    if not text:
        return ""
    t = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", text,
               flags=re.I | re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(html.unescape(t))
    t = (t.replace("â€™", "'").replace("â€“", "-")
          .replace("Â", "").replace("â€œ", '"')
          .replace("â€\x9d", '"'))
    t = unicodedata.normalize("NFC", t)
    t = t.translate(_EASTERN_DIGITS)
    t = (t.replace("’", "'").replace("‘", "'")
          .replace("“", '"').replace("”", '"'))
    t = re.sub(r"[\u200b\u2060\ufeff\u202a-\u202e"
               r"\u2066-\u2069]", "", t)
    t = re.sub(r"(?<=\d)[\u2013\u2014](?=\d)", "-", t)
    return re.sub(r"\s+", " ", t).strip()


def has_junk(raw):
    if not (raw or "").strip():
        return False
    return bool(re.search(
        r"<[a-zA-Z/][^>]*>|&(?:nbsp|amp|lt|gt);|&#\d+;|&#x[0-9a-fA-F]+;"
        r"|â€|Â|\r|\t|  +", raw or ""))


def _mask(kind, value):
    if kind == "email":
        return value[0] + "***@***"
    if kind == "cnic":
        return "*****-*******-*"
    if kind == "phone":
        return value[:2] + "**-*******"
    return "ORD-******"


def redact_pii(text):
    """Return (redacted_text, [(type, placeholder, masked), ...])."""
    findings = []
    out = text
    for kind, pattern, placeholder in PII_PATTERNS:
        def repl(m, kind=kind, placeholder=placeholder):
            findings.append((kind, placeholder,
                             _mask(kind, m.group(0))))
            return placeholder
        out = pattern.sub(repl, out)
    return out, findings


def tokens(text):
    return [t.lower() for t in TOKEN_RE.findall(text or "")]


def content_token_count(text):
    """Tokens excluding redaction placeholders, wherever they sit
    ("email:[EMAIL]" and "([PHONE])." count as no content)."""
    stripped = re.sub(r"\[(?:CNIC|EMAIL|PHONE|ORDER_ID)\]", " ",
                      text or "")
    return len(TOKEN_RE.findall(stripped))


def is_stub(cleaned_redacted):
    return content_token_count(cleaned_redacted) < MIN_TOKENS


def detect_language(text):
    letters = [c for c in text if c.isalpha()]
    if letters:
        urdu = sum(1 for c in letters
                   if "\u0600" <= c <= "\u06FF")
        if urdu / len(letters) > 0.30:
            return "ur"
    toks = tokens(text)
    hits = sum(1 for t in toks if t in ROMAN_URDU_WORDS)
    # >=3 stopwords, or a short text where they are a large share
    # ("delivery charges hain" is Roman Urdu, not English)
    if hits >= 3 or (hits >= 1 and len(toks) <= 6
                     and hits / max(len(toks), 1) >= 0.25):
        return "roman_ur"
    return "en"


def infer_category(title, text):
    """Keyword inference. ASCII keywords match on word boundaries
    ("accountant" is not Account & Login, "filtering" is not
    Product Care); Urdu-script keywords match as substrings. A
    tie for first place returns "" -- guessing between two
    categories is worse than leaving it flagged missing."""
    hay = (title + " " + text).lower()
    scored = []
    for category, keywords in CATEGORY_KEYWORDS.items():
        hits = 0
        for k in keywords:
            if k.isascii():
                hits += len(re.findall(
                    r"\b" + re.escape(k) + r"\b", hay))
            else:
                hits += hay.count(k)
        scored.append((hits, category))
    scored.sort(reverse=True)
    if not scored or scored[0][0] == 0:
        return ""
    if len(scored) > 1 and scored[1][0] == scored[0][0]:
        return ""
    return scored[0][1]


def metadata_score(doc):
    present = sum(1 for f in METADATA_FIELDS
                  if str(doc.get(f, "")).strip())
    return round(100.0 * present / len(METADATA_FIELDS), 1)


# ---------- dedupe -------------------------------------------------
def shingles(text, n=SHINGLE_N):
    toks = tokens(text)
    if len(toks) < n:
        return {tuple(toks)} if toks else set()
    return {tuple(toks[i:i + n]) for i in range(len(toks) - n + 1)}


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def keeper_key(doc):
    """Higher is a better representative (deterministic)."""
    return (metadata_score(doc), doc["version"],
            doc["updated_at"], len(doc["clean_text"]))


def best_doc(docs):
    return max(sorted(docs, key=lambda d: d["doc_id"]),
               key=keeper_key)


# ---------- chunking ------------------------------------------------
def chunk_text(text, size=CHUNK_TOKENS, overlap=CHUNK_OVERLAP):
    """Fixed whitespace-token window with overlap.

    A document shorter than the window yields exactly one chunk;
    an empty document yields none. The final chunk may be short;
    no chunk is ever empty and chunks cover every word.
    """
    words = (text or "").split()
    if not words:
        return []
    if size <= 0 or not 0 <= overlap < size:
        # negative overlap would silently skip words between
        # chunks; overlap >= size would never advance
        raise ValueError("need 0 <= overlap < chunk size")
    step = size - overlap
    chunks, start = [], 0
    while start < len(words):
        chunks.append(" ".join(words[start:start + size]))
        if start + size >= len(words):
            break
        start += step
    return chunks


# ---------- BM25 baseline (plain implementation) -------------------
class BM25:
    def __init__(self, docs_tokens, k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.docs = docs_tokens
        self.n = len(docs_tokens)
        self.avg_len = (sum(len(d) for d in docs_tokens)
                        / self.n) if self.n else 1.0
        if self.avg_len == 0:
            self.avg_len = 1.0
        df = Counter()
        for d in docs_tokens:
            df.update(set(d))
        self.idf = {t: math.log(1 + (self.n - c + 0.5) / (c + 0.5))
                    for t, c in df.items()}
        self.tf = [Counter(d) for d in docs_tokens]

    def rank(self, query_tokens, top=10):
        scores = []
        for i, tf in enumerate(self.tf):
            dl = len(self.docs[i]) or 1
            score = 0.0
            for t in set(query_tokens):
                if t not in tf:
                    continue
                f = tf[t]
                score += self.idf.get(t, 0.0) * (
                    f * (self.k1 + 1)
                    / (f + self.k1 * (1 - self.b
                                      + self.b * dl
                                      / self.avg_len)))
            scores.append((score, i))
        scores.sort(key=lambda x: (-x[0], x[1]))
        return [(i, s) for s, i in scores[:top] if s > 0]


# ---------- main pipeline -------------------------------------------
REQUIRED_COLUMNS = ["doc_id", "title", "body", "source_type",
                    "category", "language", "owner",
                    "updated_at", "version", "tags"]
LANGUAGE_ALIASES = {"urdu": "ur", "roman urdu": "roman_ur",
                    "roman_urdu": "roman_ur", "english": "en"}


def load_raw():
    """Load + validate the export. A client file with a missing
    column, blank/duplicate doc_id or junk version must fail
    loudly here, not silently overwrite dispositions downstream
    (duplicate ids) or crash mid-pipeline."""
    with open(RAW / "documents_SAMPLE.csv", newline="",
              encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED_COLUMNS
                   if c not in (reader.fieldnames or [])]
        if missing:
            raise SystemExit(
                f"documents_SAMPLE.csv missing columns: {missing}")
        rows = list(reader)
    seen = set()
    for r in rows:
        for c in REQUIRED_COLUMNS:
            r[c] = (r.get(c) or "").strip() if c != "body" \
                else (r.get(c) or "")
        if not r["doc_id"]:
            raise SystemExit("blank doc_id in input")
        if r["doc_id"] in seen:
            raise SystemExit(f"duplicate doc_id {r['doc_id']}")
        seen.add(r["doc_id"])
        m = re.search(r"\d+", r["version"])
        r["version"] = int(m.group()) if m else 1
        lang = r["language"].lower()
        r["language"] = LANGUAGE_ALIASES.get(lang, lang)
    return rows


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    raw = load_raw()
    dispositions = {}   # doc_id -> (status, related, detail)
    pii_rows = []

    # ingest + clean + redact (every doc, before any drop, so
    # planted PII in duplicates/stubs is still counted+removed)
    for doc in raw:
        cleaned = clean_text(doc["body"])
        redacted, findings = redact_pii(cleaned)
        doc["clean_text"] = redacted
        # Title and tags are published too (clean_docs, workbook,
        # BM25 index): PII hiding there leaked past a body-only
        # sweep, so they are cleaned + redacted and counted.
        doc["title"], title_findings = redact_pii(
            clean_text(doc["title"]))
        doc["tags"], tag_findings = redact_pii(doc["tags"])
        findings = findings + title_findings + tag_findings
        doc["had_junk"] = has_junk(doc["body"])
        doc["pii_count"] = len(findings)
        for kind, placeholder, masked in findings:
            pii_rows.append({
                "doc_id": doc["doc_id"], "pii_type": kind,
                "placeholder": placeholder,
                "masked_preview": masked})
    funnel = {"raw_docs": len(raw)}

    # drop empty / stub (after redaction: PII-only docs are stubs)
    alive = []
    for doc in raw:
        if is_stub(doc["clean_text"]):
            dispositions[doc["doc_id"]] = (
                "empty_or_stub", "",
                f"{content_token_count(doc['clean_text'])} "
                f"content tokens (< {MIN_TOKENS})")
        else:
            alive.append(doc)
    funnel["after_stub_drop"] = len(alive)

    # drop stale older versions: same title, version < max version
    by_title = defaultdict(list)
    for doc in alive:
        # normalised title: case/whitespace variants of one page
        # are one page
        by_title[" ".join(doc["title"].lower().split())].append(doc)
    survivors = []
    for title, group in by_title.items():
        max_v = max(d["version"] for d in group)
        newest = best_doc([d for d in group
                           if d["version"] == max_v])
        newest_cats = {d["category"].strip().lower()
                       for d in group if d["version"] == max_v}
        for doc in group:
            cat = doc["category"].strip().lower()
            # Same generic title in a different, stated category
            # is a different page, not a stale version; a missing
            # category on either side cannot prove that, so the
            # version rule still applies.
            same_page = (not cat or "" in newest_cats
                         or cat in newest_cats)
            if doc["version"] < max_v and same_page:
                dispositions[doc["doc_id"]] = (
                    "stale_version", newest["doc_id"],
                    f"version {doc['version']} superseded by "
                    f"version {max_v}")
            else:
                survivors.append(doc)
    alive = survivors
    funnel["after_stale_drop"] = len(alive)

    # exact dedupe on normalised (cleaned+redacted) text hash.
    # Title is part of the key: identical boilerplate under two
    # different titles is two pages, not a duplicate.
    clusters = []  # dicts: cluster_id, members[(doc, role, sim)]
    by_hash = defaultdict(list)
    for doc in alive:
        key = hashlib.sha256(
            (" ".join(doc["title"].lower().split()) + "\n"
             + doc["clean_text"]).encode("utf-8")).hexdigest()
        doc["text_hash"] = key
        by_hash[key].append(doc)
    alive = []
    exact_removed = 0
    for key, group in by_hash.items():
        keeper = best_doc(group)
        alive.append(keeper)
        if len(group) > 1:
            members = [(keeper, "representative", 1.0)]
            for doc in group:
                if doc is not keeper:
                    exact_removed += 1
                    dispositions[doc["doc_id"]] = (
                        "exact_duplicate", keeper["doc_id"],
                        "identical normalised title+text hash")
                    members.append((doc, "removed_exact", 1.0))
            clusters.append({"cluster_id": keeper["doc_id"],
                             "members": members})
    funnel["after_exact_dedupe"] = len(alive)

    # near dedupe: shingle Jaccard, union-find over survivors.
    # Candidate pairs via a shingle inverted index (pairs sharing
    # no shingle cannot reach the threshold).
    shingle_sets = {d["doc_id"]: shingles(d["clean_text"])
                    for d in alive}
    index = defaultdict(list)
    for doc in alive:
        for sh in shingle_sets[doc["doc_id"]]:
            index[sh].append(doc["doc_id"])
    candidate_pairs = set()
    for ids in index.values():
        if len(ids) > 1:
            ids = sorted(set(ids))
            for i in range(len(ids)):
                for j in range(i + 1, len(ids)):
                    candidate_pairs.add((ids[i], ids[j]))
    parent = {d["doc_id"]: d["doc_id"] for d in alive}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    pair_sim = {}
    guard_pairs = []  # kept pairs >= LEAKAGE_GUARD_SIM (split step)
    for a, b in sorted(candidate_pairs):
        sim = jaccard(shingle_sets[a], shingle_sets[b])
        if sim >= LEAKAGE_GUARD_SIM:
            guard_pairs.append((a, b, sim))
        if sim >= NEAR_THRESHOLD:
            pair_sim[(a, b)] = sim
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[max(ra, rb)] = min(ra, rb)
    groups = defaultdict(list)
    by_id = {d["doc_id"]: d for d in alive}
    for doc in alive:
        groups[find(doc["doc_id"])].append(doc)
    kept, near_removed = [], 0
    # merge exact clusters into near clusters where the exact
    # representative is itself near-removed (cluster id follows
    # the final representative).
    exact_cluster_of = {}
    for c in clusters:
        for doc, role, sim in c["members"]:
            exact_cluster_of[doc["doc_id"]] = c
    final_clusters = []
    for root, group in groups.items():
        keeper = best_doc(group)
        kept.append(keeper)
        members = []
        # exact-duplicate members attached to any group member
        for doc in group:
            c = exact_cluster_of.get(doc["doc_id"])
            if c:
                for m_doc, m_role, m_sim in c["members"]:
                    if m_role == "removed_exact":
                        members.append((m_doc, m_role, m_sim))
        if len(group) > 1:
            for doc in group:
                if doc is not keeper:
                    near_removed += 1
                    sim = jaccard(shingle_sets[doc["doc_id"]],
                                  shingle_sets[keeper["doc_id"]])
                    dispositions[doc["doc_id"]] = (
                        "near_duplicate", keeper["doc_id"],
                        f"shingle Jaccard {sim:.3f} to "
                        f"representative (threshold "
                        f"{NEAR_THRESHOLD})")
                    members.append((doc, "removed_near",
                                    round(sim, 4)))
        if members:
            final_clusters.append(
                {"cluster_id": keeper["doc_id"],
                 "members": [(keeper, "representative", 1.0)]
                 + members})
        keeper["cluster_id"] = keeper["doc_id"]
    clusters = final_clusters
    funnel["after_near_dedupe_kept"] = len(kept)
    for doc in kept:
        dispositions[doc["doc_id"]] = ("kept", "", "")

    # metadata repair + completeness (owner never invented)
    inferred_category = detected_language = 0
    for doc in kept:
        doc["category_inferred"] = 0
        doc["language_detected"] = 0
        if not doc["category"].strip():
            guess = infer_category(doc["title"],
                                   doc["clean_text"])
            if guess:
                doc["category"] = guess
                doc["category_inferred"] = 1
                inferred_category += 1
        if not doc["language"].strip():
            doc["language"] = detect_language(doc["clean_text"])
            doc["language_detected"] = 1
            detected_language += 1
        doc["metadata_score_pct"] = metadata_score(doc)

    # chunking
    chunk_rows = []
    for doc in sorted(kept, key=lambda d: d["doc_id"]):
        pieces = chunk_text(doc["clean_text"])
        doc["chunk_count"] = len(pieces)
        for i, piece in enumerate(pieces):
            chunk_rows.append({
                "chunk_id": f"{doc['doc_id']}-C{i:02d}",
                "doc_id": doc["doc_id"], "chunk_index": i,
                "category": doc["category"],
                "language": doc["language"],
                "char_count": len(piece),
                "token_count": len(piece.split()),
                "text": piece})

    # Split at cluster level, stratified by category,
    # deterministic hash order. Removed cluster members inherit
    # their representative's split. Leakage guard: kept pairs
    # with similarity >= LEAKAGE_GUARD_SIM (below the dedupe
    # threshold, so both survive -- 5 such planted pairs in this
    # SAMPLE) are unioned into one split group, because a
    # near-copy of a test doc sitting in train is leakage even
    # though the cluster audit alone would call it clean. (Before
    # this guard, one such pair did cross train/test.)
    def split_key(cluster_id):
        return hashlib.sha256(
            f"{SEED}:{cluster_id}".encode()).hexdigest()

    kept_ids = {d["doc_id"] for d in kept}
    guard_kept = [(a, b, sim) for a, b, sim in guard_pairs
                  if a in kept_ids and b in kept_ids]
    gparent = {d["doc_id"]: d["doc_id"] for d in kept}

    def gfind(x):
        while gparent[x] != x:
            gparent[x] = gparent[gparent[x]]
            x = gparent[x]
        return x

    for a, b, _sim in guard_kept:
        ra, rb = gfind(a), gfind(b)
        if ra != rb:
            gparent[max(ra, rb)] = min(ra, rb)
    split_groups = defaultdict(list)
    for doc in kept:
        split_groups[gfind(doc["doc_id"])].append(doc)
    # stratify by the category of each group's first doc (groups
    # are near-copies, so members normally share a category);
    # assign whole groups until the ~10% test/dev doc targets
    # for that category are met
    groups_by_category = defaultdict(list)
    for root, docs in split_groups.items():
        docs.sort(key=lambda d: d["doc_id"])
        groups_by_category[docs[0]["category"]
                           or "(missing)"].append((root, docs))
    split_of = {}
    for category, groups in groups_by_category.items():
        groups.sort(key=lambda g: split_key(g[0]))
        n = sum(len(docs) for _, docs in groups)
        n_test = max(1, round(n * 0.10)) if n >= 5 else 0
        n_dev = max(1, round(n * 0.10)) if n >= 5 else 0
        assigned_test = assigned_dev = 0
        for _root, docs in groups:
            if assigned_test < n_test:
                split = "test"
                assigned_test += len(docs)
            elif assigned_dev < n_dev:
                split = "dev"
                assigned_dev += len(docs)
            else:
                split = "train"
            for doc in docs:
                split_of[doc["doc_id"]] = split
                doc["split"] = split
    split_rows = []
    for doc in kept:
        split_rows.append({"doc_id": doc["doc_id"],
                           "cluster_id": doc["cluster_id"],
                           "split": doc["split"], "kept": 1})
    for c in clusters:
        for doc, role, sim in c["members"]:
            if role != "representative":
                split_rows.append({
                    "doc_id": doc["doc_id"],
                    "cluster_id": c["cluster_id"],
                    "split": split_of[c["cluster_id"]],
                    "kept": 0})
    split_counts = Counter(d["split"] for d in kept)
    # leakage: cluster -> set of splits (kept + removed members)
    cluster_splits = defaultdict(set)
    for row in split_rows:
        cluster_splits[row["cluster_id"]].add(row["split"])
    leakage_clusters = sum(1 for s in cluster_splits.values()
                           if len(s) > 1)
    kept_ids_by_split = defaultdict(set)
    for doc in kept:
        kept_ids_by_split[doc["split"]].add(doc["doc_id"])
    leakage_docs = sum(
        len(kept_ids_by_split[a] & kept_ids_by_split[b])
        for a in kept_ids_by_split for b in kept_ids_by_split
        if a < b)
    leakage_near_pairs = sum(
        1 for a, b, _sim in guard_kept
        if split_of[a] != split_of[b])

    # labelled eval set: templated questions from test-split docs
    title_re = re.compile(r"—\s*(.+?)\s*\(([^)]+)\)")
    test_docs = sorted(
        [d for d in kept if d["split"] == "test"],
        key=lambda d: split_key("eval:" + d["doc_id"]))
    chunks_by_doc = defaultdict(list)
    for row in chunk_rows:
        chunks_by_doc[row["doc_id"]].append(row["chunk_id"])
    eval_specs = []
    i = 0
    while len(eval_specs) < 50 and test_docs:
        doc = test_docs[i % len(test_docs)]
        variant = i // len(test_docs)
        m = title_re.search(doc["title"])
        product = m.group(1) if m else "item"
        city = m.group(2) if m else ""
        # every language gets a distinct second template: with
        # fewer test docs than questions, reusing the first
        # template verbatim duplicated questions and double-
        # counted them in hit@k/MRR
        if doc["language"] == "roman_ur" and variant == 0:
            q = (f"{city} mein {product} ke baray mein "
                 f"maloomat chahiye, {doc['category'].lower()} "
                 f"ka tareeqa kya hai?")
        elif doc["language"] == "roman_ur":
            q = (f"{product} ki {doc['category'].lower()} "
                 f"{city} mein kaisay hoti hai, tafseel "
                 f"bata dein?")
        elif doc["language"] == "ur" and variant == 0:
            q = (f"{city} میں {product} کے بارے میں معلومات "
                 f"چاہیے، طریقہ کیا ہے؟")
        elif doc["language"] == "ur":
            q = (f"{product} کی تفصیل {city} کے لیے "
                 f"بتا دیں، کیا طریقہ ہے؟")
        elif variant == 0:
            q = (f"What are the {doc['category'].lower()} rules "
                 f"for the {product} in {city}?")
        else:
            q = (f"How does the {city} desk handle "
                 f"{doc['category'].lower()} for the {product}?")
        eval_specs.append((doc, q))
        i += 1

    # BM25 baseline over title + chunk text
    title_of = {d["doc_id"]: d["title"] for d in kept}
    index_tokens = [tokens(title_of[r["doc_id"]] + " " + r["text"])
                    for r in chunk_rows]
    bm25 = BM25(index_tokens)
    eval_rows = []
    for n, (doc, question) in enumerate(eval_specs, 1):
        ranked = bm25.rank(tokens(question), top=10)
        ranked_ids = [chunk_rows[i]["chunk_id"] for i, _ in ranked]
        expected = chunks_by_doc[doc["doc_id"]]
        rank = next((pos + 1 for pos, cid in enumerate(ranked_ids)
                     if cid in expected), 0)
        eval_rows.append({
            "question_id": f"Q{n:02d}", "question": question,
            "language": doc["language"],
            "expected_doc_id": doc["doc_id"],
            "expected_chunk_ids": ";".join(expected),
            "top1_chunk_id": ranked_ids[0] if ranked_ids else "",
            "top5_chunk_ids": ";".join(ranked_ids[:5]),
            "rank_of_first_expected": rank,
            "hit_at_1": int(rank == 1),
            "hit_at_5": int(1 <= rank <= 5),
            "reciprocal_rank": round(1.0 / rank, 4) if rank else 0,
        })
    n_q = len(eval_rows) or 1
    eval_metrics = {
        "questions": len(eval_rows),
        "hit_at_1": round(sum(r["hit_at_1"] for r in eval_rows)
                          / n_q, 4),
        "hit_at_5": round(sum(r["hit_at_5"] for r in eval_rows)
                          / n_q, 4),
        "mrr": round(sum(r["reciprocal_rank"] for r in eval_rows)
                     / n_q, 4),
    }

    # readiness rubric (5 components x 20 points; method.md)
    dup_or_stale = sum(1 for s, _, _ in dispositions.values()
                       if s in ("exact_duplicate",
                                "near_duplicate", "stale_version"))
    before = {
        "usable_content": round(100 * sum(
            1 for d in raw
            if not is_stub(d["clean_text"]) and not d["had_junk"])
            / len(raw), 1),
        "duplicate_free": round(
            100 * (len(raw) - dup_or_stale) / len(raw), 1),
        "pii_free": round(100 * sum(
            1 for d in raw if d["pii_count"] == 0) / len(raw), 1),
        "metadata_completeness": round(
            sum(metadata_score(d) for d in raw) / len(raw), 1),
        "retrieval_ready": round(100 * sum(
            1 for d in raw
            if dispositions[d["doc_id"]][0] == "kept"
            and d["pii_count"] == 0 and not d["had_junk"]
            and metadata_score(d) == 100) / len(raw), 1),
    }
    # after-components are measured on the kept corpus, not
    # asserted: PII sweep over title+text, exact-hash uniqueness
    # and no kept pair at/above the near-dedupe threshold
    kept_dup_ids = set()
    for (a, b), sim in pair_sim.items():
        if a in kept_ids and b in kept_ids:
            kept_dup_ids.update((a, b))
    after = {
        "usable_content": round(100 * sum(
            1 for d in kept if not is_stub(d["clean_text"]))
            / len(kept), 1),
        "duplicate_free": round(
            100 * (len(kept) - len(kept_dup_ids)) / len(kept), 1),
        "pii_free": round(100 * sum(
            1 for d in kept
            if not redact_pii(d["title"] + " "
                              + d["clean_text"])[1])
            / len(kept), 1),
        "metadata_completeness": round(
            sum(d["metadata_score_pct"] for d in kept)
            / len(kept), 1),
        "retrieval_ready": round(100 * sum(
            1 for d in kept if d["chunk_count"] > 0)
            / len(kept), 1),
    }
    readiness = {
        "before_score": round(sum(before.values()) / 5, 1),
        "after_score": round(sum(after.values()) / 5, 1),
        "before": before, "after": after,
    }

    pii_by_type = Counter(r["pii_type"] for r in pii_rows)
    summary = {
        "pack": "P52 AI-Ready Data Preparation Pack (SAMPLE)",
        "company_sample": "Gujranwala HomeCart Online (fictional)",
        "seed": SEED,
        "funnel": funnel,
        "dropped": {
            "empty_or_stub": funnel["raw_docs"]
            - funnel["after_stub_drop"],
            "stale_version": funnel["after_stub_drop"]
            - funnel["after_stale_drop"],
            "exact_duplicate": exact_removed,
            "near_duplicate": near_removed,
        },
        "near_dedupe": {
            "method": f"word {SHINGLE_N}-gram shingle Jaccard",
            "threshold": NEAR_THRESHOLD,
            "candidate_pairs_checked": len(candidate_pairs),
            "pairs_at_or_above_threshold": len(pair_sim),
            "clusters_with_removed_members": len(clusters),
        },
        "pii": {
            "total_redacted": len(pii_rows),
            "by_type": {k: pii_by_type.get(k, 0) for k in
                        ("email", "phone", "cnic", "order_id")},
            "docs_with_pii": len({r["doc_id"] for r in pii_rows}),
        },
        "junk_docs_cleaned": sum(1 for d in raw if d["had_junk"]),
        "metadata": {
            "inferred_category": inferred_category,
            "detected_language": detected_language,
            "owner_missing_kept": sum(
                1 for d in kept if not d["owner"].strip()),
            "category_missing_kept": sum(
                1 for d in kept if not d["category"].strip()),
            "mean_score_before_pct":
                before["metadata_completeness"],
            "mean_score_after_pct":
                after["metadata_completeness"],
        },
        "kept_by_category": dict(sorted(Counter(
            d["category"] or "(missing)" for d in kept).items())),
        "kept_by_language": dict(sorted(Counter(
            d["language"] for d in kept).items())),
        "kept_by_source_type": dict(sorted(Counter(
            d["source_type"] for d in kept).items())),
        "chunks": {
            "total": len(chunk_rows),
            "window_tokens": CHUNK_TOKENS,
            "overlap_tokens": CHUNK_OVERLAP,
            "avg_tokens": round(
                sum(r["token_count"] for r in chunk_rows)
                / len(chunk_rows), 1),
            "avg_per_doc": round(len(chunk_rows) / len(kept), 2),
            "min_tokens": min(r["token_count"] for r in chunk_rows),
            "max_tokens": max(r["token_count"] for r in chunk_rows),
        },
        "splits_kept_docs": {k: split_counts.get(k, 0)
                             for k in ("train", "dev", "test")},
        "leakage": {"doc_ids_crossing_splits": leakage_docs,
                    "clusters_crossing_splits": leakage_clusters,
                    "near_pairs_ge_0.70_crossing_splits":
                        leakage_near_pairs,
                    "near_pairs_ge_0.70_kept": len(guard_kept)},
        "eval_bm25_baseline": eval_metrics,
        "readiness": readiness,
        "honest_limits": [
            "SAMPLE synthetic corpus; no real client data.",
            "No embedding model or LLM was run; BM25 is a "
            "lexical baseline only.",
            "Eval questions are templated from titles/categories, "
            "so they are easier than real user questions.",
            "Owner metadata is never invented; missing owners "
            "stay missing and cap the readiness score.",
        ],
    }

    # ---- write outputs ----
    def write_csv(name, rows, fields):
        with open(OUT / name, "w", newline="",
                  encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)

    write_csv("clean_docs_SAMPLE.csv", [{
        "doc_id": d["doc_id"], "title": d["title"],
        "clean_text": d["clean_text"],
        "source_type": d["source_type"],
        "category": d["category"],
        "category_inferred": d["category_inferred"],
        "language": d["language"],
        "language_detected": d["language_detected"],
        "owner": d["owner"], "updated_at": d["updated_at"],
        "version": d["version"], "tags": d["tags"],
        "metadata_score_pct": d["metadata_score_pct"],
        "cluster_id": d["cluster_id"], "split": d["split"],
        "chunk_count": d["chunk_count"],
    } for d in sorted(kept, key=lambda d: d["doc_id"])],
        ["doc_id", "title", "clean_text", "source_type",
         "category", "category_inferred", "language",
         "language_detected", "owner", "updated_at", "version",
         "tags", "metadata_score_pct", "cluster_id", "split",
         "chunk_count"])
    write_csv("chunks_SAMPLE.csv", chunk_rows,
              ["chunk_id", "doc_id", "chunk_index", "category",
               "language", "char_count", "token_count", "text"])
    write_csv("pii_findings_SAMPLE.csv",
              sorted(pii_rows, key=lambda r: (r["doc_id"],
                                              r["pii_type"])),
              ["doc_id", "pii_type", "placeholder",
               "masked_preview"])
    write_csv("dedupe_clusters_SAMPLE.csv", [{
        "cluster_id": c["cluster_id"], "doc_id": doc["doc_id"],
        "role": role, "similarity_to_representative": sim,
    } for c in sorted(clusters, key=lambda c: c["cluster_id"])
        for doc, role, sim in c["members"]],
        ["cluster_id", "doc_id", "role",
         "similarity_to_representative"])
    write_csv("dispositions_SAMPLE.csv", [{
        "doc_id": d["doc_id"],
        "status": dispositions[d["doc_id"]][0],
        "related_doc_id": dispositions[d["doc_id"]][1],
        "detail": dispositions[d["doc_id"]][2],
    } for d in sorted(raw, key=lambda d: d["doc_id"])],
        ["doc_id", "status", "related_doc_id", "detail"])
    write_csv("splits_SAMPLE.csv",
              sorted(split_rows, key=lambda r: r["doc_id"]),
              ["doc_id", "cluster_id", "split", "kept"])
    write_csv("eval_questions_SAMPLE.csv", eval_rows,
              ["question_id", "question", "language",
               "expected_doc_id", "expected_chunk_ids",
               "top1_chunk_id", "top5_chunk_ids",
               "rank_of_first_expected", "hit_at_1", "hit_at_5",
               "reciprocal_rank"])
    definitions = {
        "usable_content": "% docs with >=8 content tokens and "
                          "no HTML/encoding junk",
        "duplicate_free": "% docs that are not an exact/near "
                          "duplicate or stale version",
        "pii_free": "% docs containing no PII pattern",
        "metadata_completeness": "mean % of 5 metadata fields "
                                 "present (category, language, "
                                 "owner, source_type, updated_at)",
        "retrieval_ready": "before: % raw docs usable as-is "
                           "(kept, PII-free, junk-free, full "
                           "metadata); after: % kept docs "
                           "chunked with chunk metadata",
    }
    write_csv("readiness_SAMPLE.csv", [{
        "component": k, "weight_points": 20,
        "before_pct": before[k], "after_pct": after[k],
        "definition": definitions[k],
    } for k in before],
        ["component", "weight_points", "before_pct", "after_pct",
         "definition"])
    with open(OUT / "readiness_summary.json", "w",
              encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"kept {len(kept)}/{len(raw)} docs, "
          f"{len(chunk_rows)} chunks, PII redacted "
          f"{len(pii_rows)}, readiness "
          f"{readiness['before_score']} -> "
          f"{readiness['after_score']}, BM25 hit@5 "
          f"{eval_metrics['hit_at_5']} MRR {eval_metrics['mrr']}")
    return summary


if __name__ == "__main__":
    run()
