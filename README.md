## Henry Hsu — LaTeX Resume

LaTeX source for Henry Hsu's resume, in two variants, plus a cover letter template.

| | View | Download |
|---|---|---|
| Software Engineer | [PDF](https://github.com/yarikama/resume_latex/blob/main/general_resume/SWE/Henry_Hsu_Resume.pdf) | [raw](https://raw.githubusercontent.com/yarikama/resume_latex/main/general_resume/SWE/Henry_Hsu_Resume.pdf) |
| GenAI / AI Engineer | [PDF](https://github.com/yarikama/resume_latex/blob/main/general_resume/GAIE/Henry_Hsu_Resume.pdf) | [raw](https://raw.githubusercontent.com/yarikama/resume_latex/main/general_resume/GAIE/Henry_Hsu_Resume.pdf) |

### Layout

```
resumestyle.sty                all layout: packages, margins, spacing knobs, \resume* commands
data/                          every job, project, bullet and resume spec, as YAML: the source
tools/gen-resume.py            writes each resume's .tex from data/
general_resume/<LANE>/         the general resumes: generated .tex and the built PDF
applications/<application>/    one directory per application; a new one holds a resume.yml
content/
  shared/header.tex            contact details, single source, shared with the cover letters
  resume/, customized/         legacy hand-written entries that earlier applications build from
cover_letters/                 generic template; per-company letters are not tracked
tools/                         the orphan, ATS and project-bank checks behind `make check`
.claude/skills/                the resume and cover-letter processes, as Claude Code skills
```

Each bullet is stored once, under its job or project in `data/`, with the evidence
behind it. A resume is a spec that lists which bullets appear and in what order;
retarget one by editing that list, not by copying text.

### Build

```
make          # generate and build every resume, fail if any is not exactly 1 page, then the letters
make check    # the page gate plus orphan, ATS and project-bank warnings
make bank     # list every project and job in data/, one card each
make clean    # remove build artifacts (PDFs are kept and tracked)
```

Requires XeLaTeX — the documents use `fontspec`, and a pdfLaTeX build silently
produces a different, wrong PDF.

### Signature

`cover_letters/sign.png` is deliberately **not** tracked: a scanned signature does not
belong in a public repository. The template builds fine without it and picks it up
automatically if you drop your own copy into `cover_letters/`.
