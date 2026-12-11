---
name: resume
description: Tailor, build, or check Henry's LaTeX resumes. Use whenever he asks to adapt his resume to a job ad, add or drop an entry, choose which projects to feature, fix layout or page overflow, check ATS parseability, or build the PDFs. Resumes are generated from YAML: data/ holds every job, project, bullet and resume spec, and tools/gen-resume.py writes the .tex. Covers where a change goes (data/ first, never a generated .tex), how an application spec extends a general resume, and the legacy hand-written modules that sent applications still use.
---

# Resume

> **Repo root:** `~/Desktop/Projects/resume_latex`. Every path and command below is relative to it, so `cd` there first. This skill is also loaded through a symlink in `~/.claude/skills/`, which means it can be invoked from another directory, such as career-ops.

Layout, macros and vertical rhythm are documented in `CLAUDE.md`; read it before
touching `resumestyle.sty`. This skill covers **where things live and which copy you
are allowed to edit**.

## Layout

```
data/experience/<job>.yml                      one job: card, constraints, facets (bullets)
data/projects/<project>.yml                    one project: card, constraints, framings, facets
data/sections.yml                              summaries, education, skills sets, awards, open source
data/resumes/{GAIE,GAIE-NOSUM,SWE,INFRA}.yml   the general resumes: which facets, in what order
data/resumes/_base.yml                         education, awards, open source: shared by all four
applications/<application>/resume.yml          a NEW application: `extends: <general>` plus what differs
tools/gen-resume.py                            writes each spec's .tex; `make` runs it first
general_resume/<LANE>/Henry_Hsu_*_resume.tex   GENERATED, never edited -> Henry_Hsu_Resume.pdf
content/bank/private/<id>.md                   gitignored notes unsafe for a public repo
content/resume/, content/customized/           LEGACY hand-written modules; see below
```

Every resume PDF is `Henry_Hsu_Resume.pdf`, because that filename is what a recruiter
and their ATS see. Cover letters keep the company in the filename on purpose.

One directory per **application**, not per company: two roles at one employer are two
applications (`bytedance-agenteval`, `bytedance-agentsec`).

## The rule: data first, one copy of every bullet

A facet is one bullet. It is stored once, under its job or project, in light markdown
(`**bold**`, plain `%` and `&`; see `tools/texmd.py`). A resume spec only lists facet ids.

1. **A fact, a number, a constraint or a better general wording** goes in
   `data/experience/<job>.yml` or `data/projects/<project>.yml`. Every resume that lists
   that facet gets it on the next `make`. Sync career-ops' `cv.md` when a fact changed;
   `cv.md` keeps the provenance trail (who said what, when).
2. **Dropping, adding or reordering bullets** is an edit to the spec's `bullets:` list.
   Never copy a facet to change which resume shows it.
3. **Wording that only one posting needs** goes in that application's `resume.yml`
   under `local:` (a local facet, summary or skills set). If it turns out to be better
   in general, move it into `data/`.
4. A facet that differs between lanes only to fit the line is a second facet with
   `variant_of: <id>`. Keep those rare, and never keep two wordings that say the same
   thing at the same length. A project entry may override the framing's stack line
   with its own `tech:`.
5. No parentheses inside a bullet sentence (Henry, 2026-12-11): write "including A, B
   and C" or name the metric in the sentence. Titles and metadata such as
   `(yarikama.com)` or `(97K+ stars)` keep theirs. The lint flags the rest.
6. Never edit a generated `.tex`; its first lines say which spec made it.

Obey each file's `constraints`. Nothing under `unverified` or `interview_notes`, and no
facet marked `record_only` or carrying a `zone`, reaches a page. A facet no general
resume uses has a `use_when` line: read every facet of a job or project when tailoring,
not only the ones the general spec lists. Read `content/bank/private/<id>.md` when it
exists and never copy from it into a tracked file. The repo is public: a project file
names no company, application or teammate.

## Tailoring a resume to a job ad

1. List the posting's signals: the skills, systems and verbs it asks for.
2. Run `make bank` and shortlist the projects whose `signals` match, `claimable` only.
   Read each shortlisted data file whole, and the three job files.
3. Write `applications/<application>/resume.yml`:

   ```yaml
   extends: GAIE            # or GAIE-NOSUM, SWE, INFRA
   output: applications/<application>/Henry_Hsu_GAIE_resume_<application>.tex
   experience:              # any key given here replaces the general resume's
   - job: maiagent-lead
     title: Generative AI Team Lead
     bullets: [building-ai-agents, llm-evaluation, ci-cd-testing]
   local:                   # only wording this posting alone needs
     facets:
       maiagent-lead:
         agents-for-this-posting: {label: Building AI Agents, text: "..."}
   ```

4. `tools/gen-resume.py applications/<application>/resume.yml --build` writes the
   `.tex`, builds the PDF and prints the lint: pages, any bullet over two lines,
   parentheses, abbreviations, a title the job does not list. Then `make check`.
5. If tailoring surfaced a new fact or a better general wording, put it in `data/`,
   then `cv.md`.

## Legacy modules

`content/resume/` and `content/customized/` hold the hand-written `.tex` modules that
applications sent before 2026-12-11 were built from, and `content/customized/_retired/`
the ones replaced since. They are snapshots: those applications still build from them,
and each one's `as-sent/` PDF is the record of what went out. Do not write new modules
there, do not pick from them for new work, and do not "fix" them to match `data/`.
`make check` still verifies that each carries `% bank: <id>` and agrees with the data
on dates and links.

## Building

Everything builds **from the repo root**. TeX resolves `\input` against the current
directory rather than the file's own directory, so `cd applications/openai && latexmk`
breaks. latexmk does not `cd` by default, so `make` is correct.

| Command | What it does |
|---|---|
| `make` | generate every spec's `.tex`, then build every resume, letters and the generic template; fail if any resume is not exactly 1 page |
| `make check` | the same page gate plus the orphan, ATS and bank warnings |
| `make bank` | the catalog: one card per file in `data/projects/` and `data/experience/` |
| `tools/gen-resume.py SPEC --build` | generate and build one resume, with the lint |
| `make orphans` | orphan lines and over-long bullets, resumes and letters |
| `make ats` | ATS parseability score plus Greenhouse's published checklist |
| `make letters` | the per-application cover letters only |

Intermediates go to `build/`, never the working tree. Variants are in the default
build on purpose: one that nothing rebuilds goes stale silently.

## Content rules

- **One bullet, one point.** One line is the target, two is acceptable, three is not.
- **A project entry gets at most 3 bullets in at most 4 lines.** Count the rendered lines
  on the built PDF, not the source: 1 + 1 + 2 and 2 + 2 both pass, three two-line bullets
  do not. When a project has more good facets than fit, merge or cut facets rather than
  stretch the entry, so a project never outweighs the work experience above it.
  Former exception: the GAIE resume's PAPIT entry kept 3 bullets in 6 lines while it was the
  only project. Since 2026-12-08 the general GAIE resume carries yarikama.com and vLLM instead
  (Henry's call after the HireReady review), so that exception no longer applies; any new
  exception needs his say-so.
- **Order bullets by importance, then layout.** Within an entry, lead with the strongest
  quantified result, and the ones the summary quotes; bullets with no number go last.
  Where importance is close, alternate two-line and one-line bullets so the entry does not
  read as a wall. Keep a causal order when one bullet builds on another (Google: the test
  infrastructure, then the triage that runs on it, then the reproduction tool that extends
  it). Reordering is free; record the reason as a YAML comment in the spec.
- **No orphan lines.** Prefer cutting a word or two; add information only when the
  line genuinely cannot be cut further, and then add real substance, never filler.
  Never fix it with a spacing knob.
- **Both resumes fit one page with almost no slack.** Adding a bullet means trading
  one away.
- **Never invent a claim.** Every number traces to a facet's `evidence` in `data/`, and from
  there to the repo or to `cv.md`. Reframe and reorder freely; do not
  manufacture.
