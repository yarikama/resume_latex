"""Bullet text in the YAML data is light markdown; a page needs LaTeX. Both directions.

    **bold**   \\textbf{bold}        %  &   \\%  \\&
    ~          \\textasciitilde      ×      $\\times$
    –          --  (en dash in a range such as 3–5)
    vs.        vs.\\  (written plainly; the generator adds the spacing fix)

md2tex(tex2md(s)) == s for every bullet the general resumes carry; the converter
asserted it, which is what makes the generated PDFs match the hand-written ones.
"""
import re


def strip_comments(text):
    return "\n".join(l for l in text.split("\n") if not l.lstrip().startswith("%"))


def braced_args(s, i, n):
    """Read n consecutive {...} groups starting at or after index i."""
    out = []
    for _ in range(n):
        while s[i] != "{":
            i += 1
        depth, j = 0, i
        while True:
            c = s[j]
            if c == "\\":
                j += 2
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        out.append(s[i + 1:j])
        i = j + 1
    return out, i


def tex2md(s):
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"\\textbf\{([^{}]*)\}", r"**\1**", s)
    s = s.replace("\\textasciitilde", "~").replace("$\\times$", "×")
    s = s.replace("\\%", "%").replace("\\&", "&").replace("--", "–")
    s = s.replace("vs.\\ ", "vs. ")
    if "\\" in s or "{" in s:
        raise ValueError(f"LaTeX the data format cannot hold: {s[:90]}")
    return s


def md2tex(s):
    s = s.replace("%", "\\%").replace("&", "\\&").replace("–", "--")
    s = s.replace("~", "\\textasciitilde").replace("×", "$\\times$")
    s = s.replace("vs. ", "vs.\\ ")  # a mid-sentence period: keep the normal word space
    return re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", s)
