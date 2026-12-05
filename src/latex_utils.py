"""LaTeX escaping, AIM structured text formatting, and source-code preparation."""

from __future__ import annotations

import re
from pathlib import Path

_LATEX_ESCAPES = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "$": r"\$",
    "&": r"\&",
    "#": r"\#",
    "_": r"\_",
    "%": r"\%",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
    "<": r"\textless{}",
    ">": r"\textgreater{}",
    "|": r"\textbar{}",
    '"': r'{\codefont\char"0022}',
}

_ESCAPE_RE = re.compile("|".join(re.escape(k) for k in _LATEX_ESCAPES))
_NUM_ITEM_RE = re.compile(r"^(\s*)(\d+|[a-zA-Z])\.\s+(.*)$")
_BULLET_ITEM_RE = re.compile(r"^(\s*)(?:[-*•●◦▪▫‣➢➣➤–—]|o\s)\s*(.*)$")


def normalize_source_code(code: str) -> str:
    """Normalize line endings and collapse 2+ consecutive blank lines to at most 1."""
    if not code:
        return ""
    normalized = code.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    # Collapse 2 or more consecutive blank lines (including whitespace-only lines) into a single blank line
    normalized = re.sub(r"\n(?:[ \t]*\n){2,}", "\n\n", normalized)
    return normalized.strip("\n")


def escape_latex_text(text: str) -> str:
    """Escape special LaTeX characters in prose text while keeping Unicode intact."""
    if not text:
        return ""
    return _ESCAPE_RE.sub(lambda m: _LATEX_ESCAPES[m.group(0)], text)


def format_aim_latex(aim_text: str, indent_in: float, font_pt: float, leading_pt: float) -> str:
    """Convert AIM text (paragraphs and optional numbered/bulleted items) into LaTeX."""
    if not aim_text.strip():
        return ""

    lines = aim_text.replace("\r\n", "\n").split("\n")
    out: list[str] = [
        rf"\begin{{list}}{{}}{{\setlength{{\leftmargin}}{{{indent_in}in}}\setlength{{\itemindent}}{{0pt}}\setlength{{\parsep}}{{0pt}}\setlength{{\topsep}}{{0pt}}\setlength{{\partopsep}}{{0pt}}}}",
        rf"\item[] \fontsize{{{font_pt}}}{{{leading_pt}}}\selectfont\raggedright",
    ]

    state_stack: list[str] = []  # "enum" or "item"
    pending_blank = False

    def close_lists(target_depth: int = 0) -> None:
        while len(state_stack) > target_depth:
            kind = state_stack.pop()
            out.append(r"\end{enumerate}" if kind == "enum" else r"\end{itemize}")

    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            pending_blank = True
            continue

        num_match = _NUM_ITEM_RE.match(raw_line)
        bul_match = _BULLET_ITEM_RE.match(raw_line)

        if num_match:
            pending_blank = False
            indent_len = len(num_match.group(1).replace("\t", "    "))
            marker = num_match.group(2)
            body = escape_latex_text(num_match.group(3).strip())
            if indent_len == 0:
                close_lists(1)
                if not state_stack or state_stack[0] != "enum":
                    close_lists(0)
                    label_style = r"\alph*." if marker.isalpha() else r"\arabic*."
                    out.append(
                        rf"\begin{{enumerate}}[label={label_style}, leftmargin=0.25in, itemsep=3pt, parsep=0pt, topsep=4pt]"
                    )
                    if marker.isdigit() and int(marker) > 1:
                        out.append(rf"\setcounter{{enumi}}{{{int(marker) - 1}}}")
                    elif marker.isalpha() and marker.lower() != "a":
                        out.append(rf"\setcounter{{enumi}}{{{ord(marker.lower()) - ord('a')}}}")
                    state_stack.append("enum")
                out.append(rf"\item {body}")
            else:
                if not state_stack:
                    out.append(r"\begin{enumerate}[leftmargin=0.25in, itemsep=3pt, parsep=0pt, topsep=4pt]")
                    state_stack.append("enum")
                if len(state_stack) < 2:
                    label_style = r"\alph*." if marker.isalpha() else r"\arabic*."
                    out.append(
                        rf"\begin{{enumerate}}[label={label_style}, leftmargin=0.28in, itemsep=2pt, parsep=0pt, topsep=2pt]"
                    )
                    state_stack.append("enum")
                out.append(rf"\item {body}")
        elif bul_match:
            pending_blank = False
            indent_len = len(bul_match.group(1).replace("\t", "    "))
            body = escape_latex_text(bul_match.group(2).strip())
            # Nest bullets inside an active numbered list (even if unindented) so numbering never resets
            if state_stack and (indent_len > 0 or state_stack[0] == "enum"):
                if len(state_stack) < 2:
                    bullet_label = r"$\circ$" if state_stack[0] == "item" else r"\textbullet"
                    out.append(
                        rf"\begin{{itemize}}[label={bullet_label}, leftmargin=0.28in, itemsep=2pt, parsep=0pt, topsep=2pt]"
                    )
                    state_stack.append("item")
                out.append(rf"\item {body}")
            else:
                close_lists(1)
                if not state_stack or state_stack[0] != "item":
                    close_lists(0)
                    out.append(
                        r"\begin{itemize}[label=\textbullet, leftmargin=0.25in, itemsep=3pt, parsep=0pt, topsep=4pt]"
                    )
                    state_stack.append("item")
                out.append(rf"\item {body}")
        else:
            if pending_blank:
                close_lists(0)
                out.append(r"\par\vspace{4pt}")
                pending_blank = False
            else:
                close_lists(0)
            out.append(rf"{escape_latex_text(stripped)}\par")

    close_lists(0)
    out.append(r"\end{list}")
    return "\n".join(out)


def prepare_code_file(code: str, target_path: Path) -> tuple[Path, str, str]:
    """Write source code to a UTF-8 file safe for listings under XeLaTeX.

    Returns (target_path, escape_open, escape_close).
    """
    normalized = normalize_source_code(code)

    # Pick an escapeinside delimiter guaranteed not to appear in the user's code
    escape_open = "((*@"
    escape_close = "@*))"
    idx = 0
    while escape_open in normalized or escape_close in normalized:
        idx += 1
        escape_open = f"((*{idx}@"
        escape_close = f"@{idx}*))"

    buf: list[str] = []
    for line in normalized.split("\n"):
        # Insert \allowbreak hints inside unusually long unbroken tokens (e.g., long URLs)
        # so breakatwhitespace=true never overflows the right margin while short tags stay intact.
        parts = re.split(r"(\s+)", line)
        processed_parts: list[str] = []
        for part in parts:
            if not part or part.isspace() or len(part) <= 72:
                processed_parts.append(part)
            else:
                out_tok: list[str] = []
                since_break = 0
                for ch in part:
                    out_tok.append(ch)
                    since_break += 1
                    if ch in ("/", "-", "=", "&", "?", "_") and since_break >= 20:
                        out_tok.append(f"{escape_open}\\allowbreak{{}}{escape_close}")
                        since_break = 0
                processed_parts.append("".join(out_tok))
        line_proc = "".join(processed_parts)
        for ch in line_proc:
            codepoint = ord(ch)
            if ch in ("\n", "\t") or (32 <= codepoint <= 126):
                buf.append(ch)
            else:
                buf.append(f'{escape_open}\\char"{codepoint:04X}{escape_close}')
        buf.append("\n")

    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text("".join(buf).rstrip("\n") + "\n", encoding="utf-8")
    return target_path, escape_open, escape_close
