#!/usr/bin/env -S uv run --quiet
# /// script
# dependencies = ["pyyaml"]
# ///
"""Build a resume from YAML data instead of hand-written entry modules.

    data/experience/<job>.yml     one job: company, dates, titles, constraints, facets
    data/projects/<project>.yml   one project: framings (name, link, tech), facets
    data/resumes/<NAME>.yml       one resume: which facets of which entries, in order

A facet is one bullet, stored once, in light markdown (tools/texmd.py). A resume
spec only lists facet ids, so dropping or swapping a bullet is a one-line edit
and never a copied module. Everything that is not an experience or project
entry (header, summary, education, open source, awards, skills, section order)
still comes from the spec's `driver`, an ordinary .tex resume: the generator
replaces that file's experience and project \\input lines and leaves the rest.

Output goes to build/yaml/<NAME>/, which is gitignored. Nothing under content/,
general_resume/ or applications/ is written.

Usage (from the repo root):
    tools/gen-resume.py NAME [NAME ...] [--compare] [--no-build]

    --compare   also diff the generated PDF's text against the driver's own
                PDF (general_resume/<NAME>/Henry_Hsu_Resume.pdf)
    --no-build  write the .tex only

Lint, printed for every resume (a warning, never a gate):
    - a bullet longer than two lines on the page
    - parentheses in a bullet, unless the facet says `allow: [parentheses]`
    - an abbreviation (incl., e.g., etc.) or a bare "s" for seconds
    - a facet id the data does not have, a title the job does not list
"""
import argparse
import difflib
import pathlib
import re
import subprocess
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from texmd import md2tex, strip_comments  # noqa: E402

DATA = ROOT / "data"
ABBREV_RE = re.compile(r"\b(incl\.|e\.g\.|i\.e\.|etc\.|approx\.)|(?<![A-Za-z\d])\d+(?:\.\d+)? ?s\b")


def load(kind, name):
    path = DATA / kind / f"{name}.yml"
    if not path.is_file():
        sys.exit(f"error: {path.relative_to(ROOT)} not found")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def item(facet):
    label = "\\textbf{" + md2tex(facet["label"]) + ":}"
    if facet.get("link"):
        label = "\\href{" + facet["link"] + "}{\\textcolor{RoyalBlue}{" + label + "}}"
    return "      \\resumeItem{" + label + " " + md2tex(facet["text"].strip()) + "}"


def pick(entry, source, what, warns):
    out = []
    for fid in entry["bullets"]:
        facet = source["facets"].get(fid)
        if facet is None:
            sys.exit(f"error: {what} has no facet '{fid}'")
        text = facet["text"]
        if re.search(r"[()]", text) and "parentheses" not in facet.get("allow", []):
            warns.append(f"{what}/{fid}: parentheses in the bullet")
        m = ABBREV_RE.search(text)
        if m and "abbreviation" not in facet.get("allow", []):
            warns.append(f"{what}/{fid}: abbreviation '{m.group(0).strip()}'")
        out.append(item(facet))
    return out


def experience_tex(entry, warns):
    job = load("experience", entry["job"])
    if entry["title"] not in job["titles"]:
        warns.append(f"{entry['job']}: title '{entry['title']}' is not one the job lists")
    company = ("\\href{" + job["url"] + "}{\\textcolor{RoyalBlue}{\\textbf{"
               + md2tex(job["company"]) + "}}}")
    if job.get("tagline"):
        company += " -- " + md2tex(job["tagline"])
    lines = ["  \\resumeEntry",
             "    {" + entry["title"] + "}{" + md2tex(job["dates"]) + "}",
             "    {" + company + "}{" + job["location"] + "}",
             "    \\resumeItemListStart"]
    lines += pick(entry, job, entry["job"], warns)
    lines.append("    \\resumeItemListEnd%")
    return "\n".join(lines) + "\n"


def project_tex(entry, warns):
    prj = load("projects", entry["project"])
    fr = prj["framings"].get(entry["framing"])
    if fr is None:
        sys.exit(f"error: {entry['project']} has no framing '{entry['framing']}'")
    name = md2tex(fr["name"])
    if fr.get("url"):
        name = "\\textcolor{RoyalBlue}{\\href{" + fr["url"] + "}{" + name + "}}"
    lines = ["  \\resumeProjectEntry",
             "    {\\textbf{" + name + "} $|$ \\emph{" + md2tex(fr["tech"]) + "}}{"
             + md2tex(prj["dates"]) + "}",
             "    \\resumeItemListStart"]
    lines += pick(entry, prj, entry["project"], warns)
    lines.append("    \\resumeItemListEnd%")
    return "\n".join(lines) + "\n"


def pdf_lines(pdf):
    text = subprocess.run(["pdftotext", "-layout", str(pdf), "-"],
                          capture_output=True, text=True).stdout
    return [re.sub(r"\s+", " ", l).strip() for l in text.split("\n") if l.strip()]


def long_bullets(pdf):
    """Bullets that take more than two lines, read back from the page."""
    raw = subprocess.run(["pdftotext", "-layout", str(pdf), "-"],
                         capture_output=True, text=True).stdout.split("\n")
    out, cur, n = [], None, 0
    for line in [l for l in raw if l.strip()] + [""]:
        if line.lstrip().startswith("•"):
            if cur and n > 2:
                out.append((cur, n))
            cur, n = line.strip()[2:42], 1
        elif cur and line.startswith("  ") and not re.search(r"\d{4}\s*$", line):
            n += 1
        else:
            if cur and n > 2:
                out.append((cur, n))
            cur = None
    return out


def generate(name, build, compare):
    spec = load("resumes", name)
    out = ROOT / "build" / "yaml" / name
    out.mkdir(parents=True, exist_ok=True)
    rel = out.relative_to(ROOT).as_posix()
    warns, queue = [], {"experience": list(spec.get("experience", [])),
                        "projects": list(spec.get("projects", []))}
    counters = {"experience": 0, "projects": 0}

    def swap(m):
        kind = m.group(1)
        if not queue[kind]:
            return ""  # the driver has more entries than the spec: drop the extra
        entry = queue[kind].pop(0)
        counters[kind] += 1
        fname = f"{kind}-{counters[kind]}"
        tex = experience_tex(entry, warns) if kind == "experience" else project_tex(entry, warns)
        (out / f"{fname}.tex").write_text(tex, encoding="utf-8")
        return "\\input{" + rel + "/" + fname + "}"

    driver = (ROOT / spec["driver"]).read_text(encoding="utf-8")
    body = re.sub(r"\\input\{content/resume/(experience|projects)/[^}]*\}", swap, driver)
    for kind, left in queue.items():
        if left:
            warns.append(f"{len(left)} {kind} entries in the spec have no slot in the driver")
    tex = out / f"{name}.tex"
    tex.write_text(body, encoding="utf-8")
    print(f"{name}: wrote {tex.relative_to(ROOT)}")
    if build:
        r = subprocess.run(["latexmk", "-xelatex", "-interaction=nonstopmode",
                            f"-outdir={rel}", str(tex.relative_to(ROOT))],
                           cwd=ROOT, capture_output=True, text=True)
        pdf = out / f"{name}.pdf"
        if r.returncode or not pdf.is_file():
            sys.exit(f"error: latexmk failed for {name}; see {rel}/{name}.log")
        pages = re.search(r"Pages:\s+(\d+)", subprocess.run(
            ["pdfinfo", str(pdf)], capture_output=True, text=True).stdout).group(1)
        print(f"  pages: {pages}")
        if pages != "1":
            warns.append(f"{pages} pages")
        for label, n in long_bullets(pdf):
            warns.append(f"bullet '{label}...' takes {n} lines")
        if compare:
            ref = ROOT / pathlib.Path(spec["driver"]).parent / "Henry_Hsu_Resume.pdf"
            a, b = pdf_lines(ref), pdf_lines(pdf)
            if a == b:
                print(f"  text identical to {ref.relative_to(ROOT)} ({len(a)} lines)")
            else:
                print(f"  TEXT DIFFERS from {ref.relative_to(ROOT)}:")
                for d in difflib.unified_diff(a, b, "hand-written", "generated", lineterm="", n=0):
                    print("    " + d[:150])
    for w in warns:
        print(f"  warn  {w}")
    return warns


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="+")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--no-build", action="store_true")
    args = ap.parse_args()
    for name in args.names:
        generate(name, not args.no_build, args.compare)


if __name__ == "__main__":
    main()
