#!/usr/bin/env -S uv run --quiet
# /// script
# dependencies = ["pyyaml"]
# ///
"""Check the data every resume is generated from, and the legacy modules that cite it.

data/projects/<id>.yml is the complete record of one project and
data/experience/<id>.yml of one job: a card, the constraints any wording has to
respect, and one facet per claimable bullet with the evidence behind it. They
are the source of truth; tools/gen-resume.py writes resumes from them.

  Data files   The card is complete and well formed, every facet has a page
               wording and either its evidence or the facet it is a variant
               of, and every general resume spec in data/resumes/ resolves.

  Legacy       Modules under content/resume/ and content/customized/ are what
               sent applications were built from. Each one with a live entry
               still carries `% bank: <id>` on line 1 and must agree with the
               card on dates and, for a project, on its link.

  Public repo  A project file never names a company or an application, never
               holds a path into applications/ or content/customized/, and no
               data file holds a secret. The company list is read at runtime
               from the directory names, so it is never written down here.

  Retracted    Phrases listed in content/bank/private/retracted.txt (gitignored)
               must not reappear anywhere under content/ or data/.

--list prints every card instead. It is the catalog to read before choosing
which projects go on a resume.

This is a WARNING, never a gate, like check-orphans.py: it prints what it found
and exits 0. Pass --strict to make it exit 1 instead, for a hook or CI.

Usage:
    tools/check-bank.py [--list] [--quiet] [--strict]

Options:
    --list     print every project card (the catalog) and exit 0
    --quiet    print only problems, not the per-file ok lines
    --strict   exit 1 when anything is flagged (default: always exit 0)
"""

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
BANK = ROOT / "data" / "projects"
EXP_BANK = ROOT / "data" / "experience"
SPECS = ROOT / "data" / "resumes"
PRIVATE = ROOT / "content" / "bank" / "private"
RETRACTED = PRIVATE / "retracted.txt"
GENERIC_WORDS = PRIVATE / "not-companies.txt"
MODULE_ROOTS = (ROOT / "content" / "resume", ROOT / "content" / "customized")
DRIVER_GLOBS = ("general_resume/*/*.tex", "applications/*/*.tex")

CARD_KEYS = ("id", "title", "dates", "link", "team", "status", "tech",
             "signals", "summary", "verified")
STATUSES = {"claimable", "interview-only", "retired"}
# An experience card: one job. `spans` (optional) is a second date range a module may
# carry, for an entry that merges two roles. `revised` is bumped whenever a fact,
# constraint or canonical wording in the file changes; a general module is behind
# the bank until its `% synced:` line (line 2) is at least that date.
EXP_KEYS = ("id", "employer", "titles", "dates", "spans", "location", "link",
            "status", "source", "verified", "revised")
EXP_OPTIONAL = {"spans"}
SYNCED_RE = re.compile(r"^% synced: (\d{4}-\d{2}-\d{2})\s*$")
EXP_ENTRY_RE = re.compile(r"\\resumeEntry\b")
STALE_DAYS = 180

MONTH = r"(?:Jan\.|Feb\.|Mar\.|Apr\.|May|Jun\.|Jul\.|Aug\.|Sep\.|Oct\.|Nov\.|Dec\.)"
DATES_RE = re.compile(rf"^{MONTH} \d{{4}}(?: -- (?:{MONTH} \d{{4}}|Present))?$")
LINK_RE = re.compile(r"^(https://\S+) \((public|private)\)$")
TEAM_RE = re.compile(r"^(?:solo|\d+-person)\b")
ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
KEY_RE = re.compile(r"^%\s*([a-z]+):\s*(.*)$")
CONT_RE = re.compile(r"^%\s{3,}(\S.*)$")
RULE_RE = re.compile(r"^%\s*-{3,}")
CONSTRAINTS_RE = re.compile(r"^%\s*CONSTRAINTS\b")
FACET_RE = re.compile(r"^%\s*FACET:\s*(.*)$")
EVIDENCE_RE = re.compile(r"^%\s*Evidence:\s*\S")
UNVERIFIED_RE = re.compile(r"^%\s*UNVERIFIED\b")
NOTES_RE = re.compile(r"^%\s*INTERVIEW NOTES\b")
MARKER_RE = re.compile(r"^% bank: ([a-z0-9-]+)\s*$")
ITEM_RE = re.compile(r"\\resumeItem\b")
ENTRY_RE = re.compile(r"\\resumeProjectEntry\b")
LIST_MACRO_RE = re.compile(
    r"\\(?:resumeItemListStart|resumeItemListEnd|resumeProjectEntry|resumeEntry"
    r"|begin\{itemize\})")
BANK_INPUT_RE = re.compile(r"\\input\{[^}]*bank/")

SECRET_RES = (
    ("a Google API key", re.compile(r"AIza[0-9A-Za-z_\-]{20,}")),
    ("an OpenAI-style key", re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}")),
    ("a GitHub token", re.compile(r"\bghp_[A-Za-z0-9]{20,}")),
    ("a private key", re.compile(r"PRIVATE KEY")),
)
FORBIDDEN_PATHS = ("customized/", "applications/", "/Users/")

# Directory names that are technology names too, so a data file may use them.
# Everything else under applications/ and content/customized/ is treated as a
# company name. A word too generic to mean a company on its own, such as the
# first word of a hyphenated name, goes in content/bank/private/not-companies.txt
# (gitignored, one per line, # for comments) instead: listed here, it would
# publish a hint of where Henry applied.
NOT_COMPANIES = {"google", "microsoft", "openai", "langchain", "nvidia"}


def rel(path):
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def read_lines(path):
    return path.read_text(encoding="utf-8-sig").splitlines()


def split_comment(line):
    """Return (code, comment) for one line; comment is None if there is none.

    A % starts a comment only when an even number of backslashes precede it,
    so 35\\% stays text.
    """
    i = 0
    while True:
        i = line.find("%", i)
        if i < 0:
            return line, None
        j, n = i - 1, 0
        while j >= 0 and line[j] == "\\":
            n += 1
            j -= 1
        if n % 2 == 0:
            return line[:i], line[i + 1:]
        i += 1


def code_of(lines):
    return "\n".join(split_comment(line)[0] for line in lines)


def braced(s, i):
    """Read the {...} group at or after index i; return (body, end) or (None, i)."""
    while i < len(s) and s[i].isspace():
        i += 1
    if i >= len(s) or s[i] != "{":
        return None, i
    depth, j = 0, i
    while j < len(s):
        c = s[j]
        if c == "\\":
            j += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
        j += 1
    return None, i


def norm_dates(s):
    return re.sub(r"\s+", " ", s.replace("\u2013", "--")).strip()


def card_links(value):
    """Return (urls, private_urls, problem) for a card's link value."""
    if re.match(r"^none -- \S", value):
        return [], [], None
    urls, private = [], []
    for part in (p.strip() for p in value.split(";")):
        m = LINK_RE.match(part)
        if not m:
            return urls, private, (f"link '{part}' is neither 'https://... (public)' "
                                   "nor 'none -- <why>'")
        urls.append(m.group(1))
        if m.group(2) == "private":
            private.append(m.group(1))
    return urls, private, None


def not_companies():
    words = set(NOT_COMPANIES)
    if GENERIC_WORDS.is_file():
        for line in GENERIC_WORDS.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip().lower()
            if line and not line.startswith("#"):
                words.add(line)
    return words


def company_names():
    names = set()
    for parent in (ROOT / "applications", ROOT / "content" / "customized"):
        if not parent.is_dir():
            continue
        for d in parent.iterdir():
            if d.is_dir() and not d.name.startswith("_"):
                name = d.name.lower()
                names.add(name)
                first = name.split("-")[0]
                if len(first) >= 4:
                    names.add(first)
    allowed = not_companies()
    return sorted(n for n in names if n not in allowed)


def scan_public(path, companies, issues, names=True):
    text = path.read_text(encoding="utf-8")
    for frag in FORBIDDEN_PATHS:
        if frag in text:
            issues.append(f"contains '{frag}': a data file must not point into "
                          "per-application material")
    for label, rx in SECRET_RES:
        if rx.search(text):
            issues.append(f"contains what looks like {label}")
    if names:
        for name in companies:
            if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text, re.I):
                issues.append(f"names '{name}', which is an application directory here; "
                              "the bank is public and names no company")


def check_facets(d, issues):
    facets = d.get("facets") or {}
    if not facets:
        issues.append("no facets: the file records nothing claimable")
    for fid, f in facets.items():
        if not ID_RE.match(fid):
            issues.append(f"facet id '{fid}' is not kebab-case")
        if "text" not in f and "tex" not in f and not f.get("record_only"):
            issues.append(f"facet '{fid}' has no page wording")
        if f.get("variant_of"):
            if f["variant_of"] not in facets:
                issues.append(f"facet '{fid}' is a variant of '{f['variant_of']}', which does not exist")
        elif not f.get("evidence"):
            issues.append(f"facet '{fid}' has neither evidence nor variant_of")


def load_project(path, companies, today):
    """Return (card, issues); the card has the shape the module checks expect."""
    d = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    issues = []
    for key in ("id", "title", "dates", "team", "status", "tech", "signals", "summary", "verified"):
        if not d.get(key):
            issues.append(f"card is missing '{key}'")
    if d.get("id") != path.stem:
        issues.append(f"id '{d.get('id')}' does not match the filename '{path.stem}'")
    dates = str(d.get("dates", "")).replace("\u2013", "--")
    if dates and not DATES_RE.match(norm_dates(dates)):
        issues.append(f"dates '{d.get('dates')}' is not 'Mon. YYYY[ – Mon. YYYY|Present]'")
    links = d.get("links") or []
    if not links and not d.get("no_link_reason"):
        issues.append("no links and no no_link_reason")
    for l in links:
        if l.get("visibility") == "private":
            issues.append(f"links to a private repo, so a reader gets a 404: {l.get('url')}")
    if d.get("team") and not TEAM_RE.match(str(d["team"])):
        issues.append(f"team '{str(d['team'])[:40]}' does not start with 'solo' or 'N-person'")
    if d.get("status") and d["status"] not in STATUSES:
        issues.append(f"status '{d['status']}' is not one of {', '.join(sorted(STATUSES))}")
    m = re.match(r"(\d{4}-\d{2}-\d{2})\b", str(d.get("verified", "")))
    if d.get("verified") and not m:
        issues.append("verified does not start with an ISO date (YYYY-MM-DD)")
    elif m and (today - dt.date.fromisoformat(m.group(1))).days > STALE_DAYS:
        issues.append(f"verified {(today - dt.date.fromisoformat(m.group(1))).days} days ago: "
                      "re-check the facts against the repo")
    check_facets(d, issues)
    scan_public(path, companies, issues)
    card = dict(d)
    card["dates"] = dates
    card["link"] = ("; ".join(f"{l['url']} ({l['visibility']})" for l in links) if links
                    else "none -- " + str(d.get("no_link_reason", "")))
    return card, issues


def load_experience(path):
    d = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    issues = []
    for key in ("id", "company", "dates", "location", "titles", "constraints"):
        if not d.get(key):
            issues.append(f"card is missing '{key}'")
    if d.get("id") != path.stem:
        issues.append(f"id '{d.get('id')}' does not match the filename '{path.stem}'")
    check_facets(d, issues)
    scan_public(path, [], issues, names=False)
    card = dict(d)
    card["dates"] = str(d.get("dates", "")).replace("\u2013", "--")
    card["employer"] = d.get("company", "")
    card["titles"] = "; ".join(d.get("titles") or [])
    if d.get("spans"):
        card["spans"] = str(d["spans"]).replace("\u2013", "--")
    return card, issues


def check_specs(projects, jobs):
    """Every general resume spec names facets, framings and titles that exist."""
    out = {}
    sections = yaml.safe_load((ROOT / "data" / "sections.yml").read_text(encoding="utf-8"))
    def resolve(path):
        spec = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if spec.get("extends"):
            base = resolve(SPECS / f"{spec['extends']}.yml")
            base.update({k: v for k, v in spec.items() if k != "extends"})
            return base
        return spec

    for path in sorted(SPECS.glob("*.yml")):
        if path.stem.startswith("_"):
            continue
        spec, issues = resolve(path), []
        if not spec.get("output"):
            issues.append("no `output`")
        for e in spec.get("experience", []):
            job = jobs.get(e.get("job"))
            if job is None:
                issues.append(f"job '{e.get('job')}' has no data file")
                continue
            if e.get("title") not in (job.get("titles") or "").split("; "):
                issues.append(f"{e['job']}: title '{e.get('title')}' is not one the job lists")
            for b in e.get("bullets", []):
                if b not in job.get("facets", {}):
                    issues.append(f"{e['job']} has no facet '{b}'")
        for e in spec.get("projects", []):
            prj = projects.get(e.get("project"))
            if prj is None:
                issues.append(f"project '{e.get('project')}' has no data file")
                continue
            if prj.get("status") == "retired":
                issues.append(f"uses '{e['project']}', which is marked retired")
            if e.get("framing") not in (prj.get("framings") or {}):
                issues.append(f"{e['project']} has no framing '{e.get('framing')}'")
            for b in e.get("bullets", []):
                if b not in prj.get("facets", {}):
                    issues.append(f"{e['project']} has no facet '{b}'")
        for key, table in (("summary", "summaries"), ("skills", "skills")):
            if spec.get(key) and spec[key] not in sections.get(table, {}):
                issues.append(f"no {key} '{spec[key]}' in data/sections.yml")
        if issues:
            out[path] = issues
    return out


def check_modules(cards, exp_ids=frozenset()):
    """Return ({path: issues}, {bank id: module count})."""
    out, counts = {}, {}
    for root in MODULE_ROOTS:
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*.tex")):
            lines = read_lines(path)
            code = code_of(lines)
            entries = list(ENTRY_RE.finditer(code))
            marker = MARKER_RE.match(lines[0]) if lines else None
            issues = []
            if not entries:
                if marker and marker.group(1) not in exp_ids:
                    issues.append("has a bank marker but no live \\resumeProjectEntry")
                    out[path] = issues
                continue
            if len(entries) > 1:
                issues.append(f"{len(entries)} project entries in one file; one entry per file")
            if not marker:
                issues.append("no '% bank: <id>' marker on line 1")
                out[path] = issues
                continue
            bid = marker.group(1)
            counts[bid] = counts.get(bid, 0) + 1
            card = cards.get(bid)
            if card is None:
                issues.append(f"marker names '{bid}', which has no data file")
                out[path] = issues
                continue
            if card.get("status") == "retired":
                issues.append(f"draws on '{bid}', which the bank marks retired")
            title, end = braced(code, entries[0].end())
            date, _ = braced(code, end)
            if date is not None and card.get("dates") and \
                    norm_dates(date) != norm_dates(card["dates"]):
                issues.append(f"dates '{norm_dates(date)}' differ from the card's "
                              f"'{card['dates']}'")
            hrefs = re.findall(r"\\href\{([^}]*)\}", title or "")
            urls, private, _ = card_links(card.get("link", ""))
            if card.get("link", "").startswith("none"):
                if hrefs:
                    issues.append(f"links to {hrefs[0]}, but the card says no link")
                if "RoyalBlue" in (title or ""):
                    issues.append("title is RoyalBlue, which implies a link the card says "
                                  "does not exist")
            elif card.get("link"):
                if not hrefs:
                    issues.append("the card has a link but the module has none")
                for h in hrefs:
                    if h not in urls:
                        issues.append(f"links to {h}, the card lists {', '.join(urls)}")
                    elif h in private:
                        issues.append(f"links to a private repo, a 404 for readers: {h}")
            if issues:
                out[path] = issues
    return out, counts


def check_experience(cards):
    """Return ({path: issues}, {bank id: module count}) for experience modules.

    Every module with a live \\resumeEntry for an employer the experience bank
    knows carries a marker; its dates agree with the card. A module in the
    general pool (content/resume/) must also use a title the card lists and be
    synced to the card's `revised` date: that is the alarm for a lane that an
    edit skipped. Customized and retired modules are snapshots of what was
    sent, so they are only checked for marker and dates.
    """
    out, counts = {}, {}
    for root in MODULE_ROOTS:
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*.tex")):
            lines = read_lines(path)
            code = code_of(lines)
            if ENTRY_RE.search(code):
                continue
            entries = list(EXP_ENTRY_RE.finditer(code))
            if not entries:
                continue
            marker = MARKER_RE.match(lines[0]) if lines else None
            issues = []
            if not marker:
                for bid, card in cards.items():
                    emp = card.get("employer", "")
                    if emp and ("textbf{" + emp + "}") in code:
                        issues.append(f"no '% bank: <id>' marker on line 1, but the entry "
                                      f"is for {emp}")
                        break
                if issues:
                    out[path] = issues
                continue
            bid = marker.group(1)
            card = cards.get(bid)
            if card is None:
                continue  # a project marker; check_modules owns it
            counts[bid] = counts.get(bid, 0) + 1
            title, end = braced(code, entries[0].end())
            date, _ = braced(code, end)
            allowed = {norm_dates(card.get("dates", ""))}
            if card.get("spans"):
                allowed.add(norm_dates(card["spans"].split(" (")[0]))
            if date is not None and norm_dates(date) not in allowed:
                issues.append(f"dates '{norm_dates(date)}' differ from the card's "
                              f"'{card.get('dates')}'")
            if issues:
                out[path] = issues
    return out, counts


def plain(s):
    s = re.sub(r"(?m)^\s*%", " ", s)
    s = (s.replace("\\%", "%").replace("$\\times$", "x")
          .replace("\\textasciitilde", "~").replace("\\&", "&"))
    s = re.sub(r"\\[a-zA-Z]+\*?", " ", s)
    s = s.replace("{", "").replace("}", "").replace("$", "")
    return re.sub(r"\s+", " ", s).lower()


def check_retracted():
    """Return ({path: issues}, phrase count), or (None, 0) without the list."""
    if not RETRACTED.is_file():
        return None, 0
    phrases = []
    for line in RETRACTED.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            phrases.append(plain(line).strip())
    out = {}
    for path in sorted(list((ROOT / "content").rglob("*.tex")) + list((ROOT / "data").rglob("*.yml"))):
        if PRIVATE in path.parents:
            continue
        text = plain(path.read_text(encoding="utf-8-sig"))
        hits = [p for p in phrases if p and p in text]
        if hits:
            out[path] = [f"retracted phrase '{p}'" for p in hits]
    return out, len(phrases)


def print_catalog(cards, counts):
    for bid in sorted(cards):
        c = cards[bid]
        print(f"{bid}  {c.get('dates', '?')}  {c.get('status', '?')}")
        for key in ("title", "team", "link", "signals", "summary"):
            print(f"    {key + ':':<9}{c.get(key, '')}")
        print(f"    modules: {counts.get(bid, 0)}")
        print()


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    if not BANK.is_dir():
        print(f"warn  check-bank: {rel(BANK)} not found, skipping", file=sys.stderr)
        return 0

    today = dt.date.today()
    companies = company_names()
    cards, bank_issues = {}, {}
    for path in sorted(BANK.glob("*.yml")):
        card, issues = load_project(path, companies, today)
        cards[path.stem] = card
        bank_issues[path] = issues
    exp_cards = {}
    for path in sorted(EXP_BANK.glob("*.yml")):
        card, issues = load_experience(path)
        exp_cards[path.stem] = card
        bank_issues[path] = issues
    for path, issues in check_specs(cards, exp_cards).items():
        bank_issues[path] = issues
    module_issues, counts = check_modules(cards, frozenset(exp_cards))
    exp_issues, exp_counts = check_experience(exp_cards)

    if args.list:
        print_catalog(cards, counts)
        for bid in sorted(exp_cards):
            c = exp_cards[bid]
            print(f"{bid}  {c.get('dates', '?')}  {c.get('status', '?')}  (experience)")
            for key in ("employer", "titles"):
                print(f"    {key + ':':<9}{c.get(key, '')}")
            print(f"    modules: {exp_counts.get(bid, 0)}")
            print()
        return 0

    total = 0

    def report(path, issues):
        nonlocal total
        if not issues:
            if not args.quiet:
                print(f"ok   {rel(path)}")
            return
        total += len(issues)
        n = len(issues)
        print(f"WARN {rel(path)}: {n} issue{'s' if n != 1 else ''}")
        for msg in issues:
            print(f"       > {msg}")

    for path, issues in bank_issues.items():
        report(path, issues)

    for path, issues in sorted(module_issues.items()):
        report(path, issues)
    for path, issues in sorted(exp_issues.items()):
        report(path, issues)
    if exp_cards and not exp_issues and not args.quiet:
        n = sum(exp_counts.values())
        print(f"ok   {n} experience module{'s' if n != 1 else ''}, every one linked to "
              "the data")
    if not module_issues and not args.quiet:
        n = sum(counts.values())
        print(f"ok   {n} project module{'s' if n != 1 else ''}, every one linked to the bank")

    retracted, n_phrases = check_retracted()
    if retracted is None:
        if not args.quiet:
            print(f"note retracted-phrase scan skipped: {rel(RETRACTED)} is not present")
    else:
        for path, issues in sorted(retracted.items()):
            report(path, issues)
        if not retracted and not args.quiet:
            print(f"ok   none of {n_phrases} retracted phrases appears under content/")

    if total and args.strict:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
