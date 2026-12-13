# Every resume lives in its own directory and every resume PDF is called
# Henry_Hsu_Resume.pdf, because that filename is what a recruiter and their ATS
# actually see. The .tex keeps a descriptive name so eleven editor tabs are
# still tellable apart; latexmk's -jobname decouples the two.
#
#   general_resume/SWE/Henry_Hsu_SWE_resume.tex  -> general_resume/SWE/Henry_Hsu_Resume.pdf
#   applications/openai/..._openai.tex           -> applications/openai/Henry_Hsu_Resume.pdf
#
# general_resume/ holds the two resumes that keep evolving; applications/ holds
# one directory per APPLICATION (company plus role, hence bytedance-agenteval
# and bytedance-agentsec) carrying that application's resume, cover letter and
# any supplement. The split mirrors content/resume/ versus content/customized/.
#
# EVERY .tex here is built FROM THE REPO ROOT. TeX resolves \input against the
# current directory, not the file's own directory, so `cd applications/openai
# && latexmk ...` breaks. Use make.
# Resumes are generated. data/resumes/<NAME>.yml (the general resumes) and
# applications/<slug>/resume.yml (new applications) are specs; tools/gen-resume.py
# writes each one's .tex from the data under data/. It runs on every `make`, before
# the wildcards below, and only rewrites a .tex whose content changed, so latexmk
# rebuilds nothing that did not move. An application without a resume.yml is a
# legacy hand-written one and is built from its own .tex as before.
GEN_STATUS := $(shell tools/gen-resume.py --all --quiet >&2 || echo FAIL)
ifeq ($(GEN_STATUS),FAIL)
$(error tools/gen-resume.py failed; run it by hand to see why)
endif

GENERAL_DIRS := $(sort $(dir $(wildcard general_resume/*/Henry_Hsu_*.tex)))
APP_DIRS     := $(sort $(dir $(wildcard applications/*/Henry_Hsu_*.tex)))
RESUME_DIRS  := $(GENERAL_DIRS) $(APP_DIRS)
RESUME_PDFS  := $(addsuffix Henry_Hsu_Resume.pdf,$(RESUME_DIRS))

# Cover letters keep the company in the filename ON PURPOSE. A resume names no
# company, so attaching the wrong one costs you a slightly less tailored
# document; a cover letter names the company in its first line, so attaching
# the wrong one is unrecoverable. The generic name is only safe where the
# content is generic.
# A cover letter's PDF is named for the CANDIDATE, not the company, exactly as a
# resume's is: the filename's job is to say whose application this is, and the
# directory already says which application it is. Before this, every letter built
# to cover_letter_<company>.pdf, so a recruiter downloading both attachments got
# one file with Henry's name on it and one anonymous file.
#
# The .tex keeps the company in its name, which is where the company belongs: it
# is what the glob below matches, what tells ten editor tabs apart, and what
# guards against opening the wrong source.
#
# A directory holding TWO cover letters cannot give both the same PDF name, so
# those directories keep the old per-file naming rather than silently
# overwriting one letter with another. applications/fervo/ is the only one
# today, and it is really two applications sharing a directory against the
# convention recorded in CLAUDE.md ("one directory per APPLICATION"); splitting
# it the way bytedance-agenteval / bytedance-agentsec are split would let it use
# the clean name too.
COVER_TEX       := $(wildcard applications/*/cover_letter_*.tex)
SUPPLEMENT_TEX  := $(wildcard applications/*/*_supplement.tex)
LETTER_TEX      := $(COVER_TEX) $(SUPPLEMENT_TEX)

COVER_DIRS      := $(sort $(dir $(COVER_TEX)))
COVER_DIRS_ONE  := $(foreach d,$(COVER_DIRS),$(if $(filter 1,$(words $(filter $(d)%,$(COVER_TEX)))),$(d)))
COVER_DIRS_MANY := $(filter-out $(COVER_DIRS_ONE),$(COVER_DIRS))

COVER_PDFS_CLEAN := $(addsuffix Henry_Hsu_Cover_Letter.pdf,$(COVER_DIRS_ONE))
COVER_PDFS_LEGACY := $(patsubst %.tex,%.pdf,$(foreach d,$(COVER_DIRS_MANY),$(filter $(d)%,$(COVER_TEX))))
LETTER_PDFS := $(COVER_PDFS_CLEAN) $(COVER_PDFS_LEGACY) $(SUPPLEMENT_TEX:.tex=.pdf)

# XeLaTeX is required -- the preamble uses fontspec. A pdfLaTeX build silently
# produces a different, wrong PDF.
# -auxdir keeps .aux/.log/.fls/.fdb_latexmk/.out/.xdv out of the working tree.
# Reproducible builds. XeLaTeX stamps the wall clock into the PDF's
# /CreationDate and /ID, so re-running make with no source change produced
# byte-different PDFs and dirtied eleven tracked binaries every time. Pinning
# SOURCE_DATE_EPOCH makes the same input give the same bytes, so `git status`
# after a build means a real change.
#
# It is a fixed constant rather than something derived from git: the PDFs are
# committed alongside the sources they are built from, so any git-derived
# timestamp moves the moment you commit and the tree is dirty again on the next
# build. The cost is that a PDF's stated creation date stays at the value below
# until someone bumps it -- metadata nobody reads, traded for a clean tree.
# Bump it (any `date +%s`) when you want the PDFs to claim a newer date.
SOURCE_DATE_EPOCH := 1789689600
export SOURCE_DATE_EPOCH
export FORCE_SOURCE_DATE = 1

LATEXMK := latexmk -xelatex -interaction=nonstopmode -auxdir=build

# Every document gets its own aux directory, build/<its directory with / as _>,
# the same name tools/gen-resume.py --build uses. All the resumes share one
# jobname, so with a single shared directory each build overwrote the last one's
# .aux and .fdb_latexmk: nothing could run in parallel, and latexmk recompiled
# every resume on every run because the dependency record it found belonged to
# another document. A later -auxdir on the command line replaces the one above.
auxdir = -auxdir=build/$(subst /,_,$(patsubst %/,%,$(1)))

# Documents are independent, so build them side by side. JOBS=1 gives the old
# one-at-a-time build, whose output is easier to read when one of them fails.
JOBS ?= $(shell sysctl -n hw.ncpu 2>/dev/null || nproc 2>/dev/null || echo 4)
MAKEFLAGS += -j$(JOBS)
ORPHANS := python3 tools/check-orphans.py
ATS     := python3 tools/check-ats.py
BANK    := tools/check-bank.py

.PHONY: all ats bank check clean cover letters orphans $(RESUME_PDFS) $(LETTER_PDFS)

# Build every resume, verify each still fits on one page, then the letters and
# the tracked generic template.
all: check letters cover

# One generated rule per resume directory. The targets are deliberately phony
# so latexmk runs every time and makes the decision itself: it knows the real
# dependency graph (resumestyle.sty plus every \input'ed content module,
# recorded in the .fls file) and compares file CONTENTS, so it catches
# same-second edits that make's mtime check misses, and exits immediately when
# there is nothing to do. A no-op pass over all eleven costs under two seconds.
#
# Variants are in the default build on purpose: one that nothing rebuilds goes
# stale silently, which is how nine of them kept a broken text layer after the
# fix had already landed in content/shared/header.tex.
define RESUME_RULE
$(1)Henry_Hsu_Resume.pdf: $(wildcard $(1)Henry_Hsu_*.tex)
	@$$(LATEXMK) $(call auxdir,$(1)) -outdir=$(1) -jobname=Henry_Hsu_Resume $$<
endef
$(foreach d,$(RESUME_DIRS),$(eval $(call RESUME_RULE,$(d))))

# One rule per single-letter directory, mirroring RESUME_RULE above.
define COVER_RULE
$(1)Henry_Hsu_Cover_Letter.pdf: $(filter $(1)%,$(COVER_TEX))
	@$$(LATEXMK) $(call auxdir,$(1)) -outdir=$(1) -jobname=Henry_Hsu_Cover_Letter $$<
endef
$(foreach d,$(COVER_DIRS_ONE),$(eval $(call COVER_RULE,$(d))))

# Supplements, and cover letters in a directory that holds more than one, keep
# their own basenames.
$(COVER_PDFS_LEGACY) $(SUPPLEMENT_TEX:.tex=.pdf): %.pdf: %.tex
	@$(LATEXMK) $(call auxdir,$(dir $@)) -outdir=$(dir $@) $<

letters: $(LETTER_PDFS)

check: $(RESUME_PDFS)
	@status=0; \
	for pdf in $(RESUME_PDFS); do \
	  pages=$$(pdfinfo $$pdf | awk '/^Pages:/ {print $$2}'); \
	  if [ "$$pages" = "1" ]; then \
	    echo "ok   $$pdf (1 page)"; \
	  else \
	    echo "FAIL $$pdf is $$pages pages -- must be exactly 1"; \
	    status=1; \
	  fi; \
	done; \
	$(ORPHANS) $(RESUME_PDFS) || true; \
	$(ATS) $(RESUME_PDFS) || true; \
	$(BANK) || true; \
	exit $$status

# Orphan lines are a WARNING, never a gate. Unlike the page count, which is
# binary, this is a heuristic over the PDF's real text geometry, and a short
# last line is occasionally the right call -- so it reports and lets the build
# pass. `make check` covers the resumes; `make orphans` adds every letter.
# Prefer cutting a word or two; add information only when the line cannot be
# cut further, and never touch a spacing knob.
orphans:
	@$(ORPHANS) $(RESUME_PDFS) $(LETTER_PDFS) $(wildcard cover_letters/*.pdf)

# ATS parseability, 0-100 plus a letter grade, on the same weights as
# career-ops' verify-ats.mjs but measured on the PDF an ATS actually receives,
# plus Greenhouse's own published parse-failure list as a separate pass/fail
# section. Also a warning and not a gate. Resumes only, since the rubric
# expects Experience / Education / Skills headings that a letter never carries.
ats:
	@$(ATS) $(RESUME_PDFS)

# The project catalog: one card per file in content/bank/projects/, the complete
# record of every project and the source of truth for project facts. Read it
# before choosing which projects go on a resume. `make check` runs the same
# script without --list, which checks the bank and that every project module
# carries a `% bank: <id>` marker that agrees with its card. A warning, not a gate.
bank:
	@$(BANK) --list

# The generic template is the one letter still built from inside its own
# directory: it \input's ../content/shared/header and sign.png relative to
# cover_letters/. The per-application letters were rewritten to root-relative
# paths when they moved, so they build from the root like everything else.
cover:
	@cd cover_letters && $(LATEXMK) cover_letter.tex

clean:
	rm -rf build cover_letters/build
	find . -name "*.synctex.gz" -delete
	cd cover_letters && $(LATEXMK) -c cover_letter.tex >/dev/null
