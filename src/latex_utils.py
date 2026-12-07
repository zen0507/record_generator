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


def format_aim_latex(
    aim_text: str,
    indent_in: float,
    font_pt: float,
    leading_pt: float,
    style_opts: dict[str, Any] | None = None,
) -> str:
    """Convert AIM text (paragraphs and optional numbered/bulleted items) into LaTeX."""
    if not aim_text.strip():
        return ""

    opts = style_opts or {}
    align = opts.get("body_alignment", "left")
    align_cmd = r"\centering" if align == "center" else (r"\raggedleft" if align == "right" else r"\raggedright")
    font_name = opts.get("body_font") or ""
    font_cmd = rf"\fontspec{{{font_name}}}" if font_name else ""
    par_space = float(opts.get("paragraph_spacing_pt", 4))
    item_sep = float(opts.get("list_item_spacing_pt", 3))
    num_style = opts.get("list_number_style", "")
    sub_bullet = opts.get("sub_bullet_style", r"\textbullet")
    if sub_bullet == "circle":
        sub_bullet_tex = r"$\circ$"
    elif sub_bullet == "square":
        sub_bullet_tex = r"$\blacksquare$"
    elif sub_bullet == "dash":
        sub_bullet_tex = "--"
    else:
        sub_bullet_tex = r"\textbullet"

    lines = aim_text.replace("\r\n", "\n").split("\n")
    out: list[str] = [
        rf"\begin{{list}}{{}}{{\setlength{{\leftmargin}}{{{indent_in}in}}\setlength{{\itemindent}}{{0pt}}\setlength{{\parsep}}{{{par_space}pt}}\setlength{{\topsep}}{{0pt}}\setlength{{\partopsep}}{{0pt}}}}",
        rf"\item[] {font_cmd}\fontsize{{{font_pt}}}{{{leading_pt}}}\selectfont{align_cmd}",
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
            body = format_rich_inline_latex(num_match.group(3).strip())
            if indent_len == 0:
                close_lists(1)
                if not state_stack or state_stack[0] != "enum":
                    close_lists(0)
                    label_style = _enum_label_for_style(num_style) if num_style else (r"\alph*." if marker.isalpha() else r"\arabic*.")
                    out.append(
                        rf"\begin{{enumerate}}[label={label_style}, leftmargin=0.25in, itemsep={item_sep}pt, parsep=0pt, topsep=4pt]"
                    )
                    if marker.isdigit() and int(marker) > 1:
                        out.append(rf"\setcounter{{enumi}}{{{int(marker) - 1}}}")
                    elif marker.isalpha() and marker.lower() != "a":
                        out.append(rf"\setcounter{{enumi}}{{{ord(marker.lower()) - ord('a')}}}")
                    state_stack.append("enum")
                out.append(rf"\item {body}")
            else:
                if not state_stack:
                    out.append(rf"\begin{{enumerate}}[leftmargin=0.25in, itemsep={item_sep}pt, parsep=0pt, topsep=4pt]")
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
            body = format_rich_inline_latex(bul_match.group(2).strip())
            # Nest bullets inside an active numbered list (even if unindented) so numbering never resets
            if state_stack and (indent_len > 0 or state_stack[0] == "enum"):
                if len(state_stack) < 2:
                    bullet_label = r"$\circ$" if state_stack[0] == "item" else sub_bullet_tex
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
                        rf"\begin{{itemize}}[label={sub_bullet_tex}, leftmargin=0.25in, itemsep={item_sep}pt, parsep=0pt, topsep=4pt]"
                    )
                    state_stack.append("item")
                out.append(rf"\item {body}")
        else:
            if pending_blank:
                close_lists(0)
                out.append(rf"\par\vspace{{{par_space}pt}}")
                pending_blank = False
            else:
                close_lists(0)
            out.append(rf"{format_rich_inline_latex(stripped)}\par")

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


def format_rich_inline_latex(text: str) -> str:
    """Convert light rich-text markers (**bold**, *italic*, __underline__, $math$) to LaTeX safely."""
    if not text:
        return ""
    # Preserve inline math $...$ before escaping prose
    token_re = re.compile(r"(\$\$[^$]+\$\$|\$[^$\n]+\$|\*\*[^*]+\*\*|__[^_]+__|\*[^*\n]+\*)")
    parts: list[str] = []
    pos = 0
    for m in token_re.finditer(text):
        if m.start() > pos:
            parts.append(escape_latex_text(text[pos : m.start()]))
        tok = m.group(0)
        if tok.startswith("$$") or tok.startswith("$"):
            parts.append(tok)
        elif tok.startswith("**") and tok.endswith("**"):
            parts.append(rf"\textbf{{{escape_latex_text(tok[2:-2])}}}")
        elif tok.startswith("__") and tok.endswith("__"):
            parts.append(rf"\underline{{{escape_latex_text(tok[2:-2])}}}")
        elif tok.startswith("*") and tok.endswith("*"):
            parts.append(rf"\textit{{{escape_latex_text(tok[1:-1])}}}")
        pos = m.end()
    if pos < len(text):
        parts.append(escape_latex_text(text[pos:]))
    return "".join(parts)


def _enum_label_for_style(style: str, custom_sym: str = "") -> str:
    mapping = {
        "1": r"\arabic*.",
        "01": r"0\arabic*.",
        "(1)": r"(\arabic*)",
        "(a)": r"(\alph*)",
        "a": r"\alph*.",
        "A": r"\Alph*.",
        "(i)": r"(\roman*)",
        "i": r"\roman*.",
        "I": r"\Roman*.",
    }
    if style == "custom" and custom_sym:
        return escape_latex_text(custom_sym)
    return mapping.get(style, r"\arabic*.")


def format_blocks_latex(
    blocks: list[dict[str, Any]],
    section_cfg: dict[str, Any],
    global_cfg: dict[str, Any],
    exp_work_dir: Path | None = None,
) -> str:
    """Render structured content blocks (paragraphs, lists, nested Q&A, tables, math, notes, dividers, images, code) to LaTeX."""
    if not blocks:
        return ""

    sizes = global_cfg.get("sizes", {})
    pd = global_cfg.get("page_design", {})
    indent_in = float(section_cfg.get("indent_in", 0.5))
    font_pt = float(section_cfg.get("body_pt") or sizes.get("aim_pt", 12))
    leading_pt = float(section_cfg.get("line_spacing_pt") or sizes.get("aim_leading_pt", 16))
    par_space_pt = float(section_cfg.get("paragraph_spacing_pt", pd.get("paragraph_spacing_pt", 3)))
    list_item_sep = float(section_cfg.get("list_item_spacing_pt", 3))
    first_line_in = float(section_cfg.get("first_line_indent_in", 0.0))
    align = section_cfg.get("body_alignment", "left")
    align_cmd = r"\centering" if align == "center" else (r"\raggedleft" if align == "right" else r"\raggedright")
    num_style = section_cfg.get("list_number_style", "1")
    sub_style = section_cfg.get("sub_number_style", "(a)")
    custom_sym = section_cfg.get("custom_number_symbol", "")

    out: list[str] = [
        rf"\begin{{list}}{{}}{{\setlength{{\leftmargin}}{{{indent_in}in}}\setlength{{\itemindent}}{{{first_line_in}in}}\setlength{{\parsep}}{{{par_space_pt}pt}}\setlength{{\topsep}}{{0pt}}\setlength{{\partopsep}}{{0pt}}}}",
        rf"\item[] \fontsize{{{font_pt}}}{{{leading_pt}}}\selectfont{align_cmd}",
    ]

    for idx, blk in enumerate(blocks, start=1):
        btype = blk.get("type", "paragraph")
        if btype in ("paragraph", "rich_text"):
            txt = blk.get("text", "").strip()
            if txt:
                out.append(rf"{format_rich_inline_latex(txt)}\par\vspace{{{par_space_pt}pt}}")
        elif btype == "heading":
            txt = blk.get("text", "").strip()
            if txt:
                out.append(rf"\needspace{{3\baselineskip}}\noindent\textbf{{{format_rich_inline_latex(txt)}}}\par\nopagebreak[4]\vspace{{2pt}}")
        elif btype == "numbered_list":
            items = [str(x).strip() for x in (blk.get("items") or []) if str(x).strip()]
            if items:
                lbl = _enum_label_for_style(blk.get("style", num_style), custom_sym)
                out.append(rf"\begin{{enumerate}}[label={lbl}, leftmargin=0.25in, itemsep={list_item_sep}pt, parsep=0pt, topsep=4pt]")
                for it in items:
                    out.append(rf"\item {format_rich_inline_latex(it)}")
                out.append(r"\end{enumerate}")
        elif btype == "bullet_list":
            items = [str(x).strip() for x in (blk.get("items") or []) if str(x).strip()]
            if items:
                sym = blk.get("symbol", r"\textbullet")
                out.append(rf"\begin{{itemize}}[label={sym}, leftmargin=0.25in, itemsep={list_item_sep}pt, parsep=0pt, topsep=4pt]")
                for it in items:
                    out.append(rf"\item {format_rich_inline_latex(it)}")
                out.append(r"\end{itemize}")
        elif btype == "nested_list":
            items = blk.get("items") or []
            if items:
                lbl = _enum_label_for_style(blk.get("style", num_style), custom_sym)
                sub_lbl = _enum_label_for_style(blk.get("sub_style", sub_style))
                out.append(rf"\begin{{enumerate}}[label={lbl}, leftmargin=0.25in, itemsep={list_item_sep}pt, parsep=0pt, topsep=4pt]")
                for entry in items:
                    if isinstance(entry, dict):
                        out.append(rf"\item {format_rich_inline_latex(str(entry.get('text', '')))}")
                        subs = [str(s).strip() for s in (entry.get("subitems") or []) if str(s).strip()]
                        if subs:
                            out.append(rf"\begin{{enumerate}}[label={sub_lbl}, leftmargin=0.28in, itemsep=2pt, parsep=0pt, topsep=2pt]")
                            for s in subs:
                                out.append(rf"\item {format_rich_inline_latex(s)}")
                            out.append(r"\end{enumerate}")
                    else:
                        out.append(rf"\item {format_rich_inline_latex(str(entry))}")
                out.append(r"\end{enumerate}")
        elif btype == "question":
            qtxt = str(blk.get("text", "")).strip()
            subs = [str(s).strip() for s in (blk.get("subquestions") or []) if str(s).strip()]
            keep = bool(blk.get("keep_together", True))
            if keep:
                out.append(r"\needspace{4\baselineskip}\begin{samepage}")
            if qtxt:
                out.append(rf"\noindent\textbf{{Q:}} {format_rich_inline_latex(qtxt)}\par\vspace{{2pt}}")
            if subs:
                sub_lbl = _enum_label_for_style(blk.get("sub_style", sub_style))
                out.append(rf"\begin{{enumerate}}[label={sub_lbl}, leftmargin=0.28in, itemsep=2pt, parsep=0pt, topsep=2pt]")
                for s in subs:
                    out.append(rf"\item {format_rich_inline_latex(s)}")
                out.append(r"\end{enumerate}")
            if keep:
                out.append(r"\end{samepage}")
            out.append(rf"\vspace{{{par_space_pt}pt}}")
        elif btype == "qa":
            qtxt = str(blk.get("question", "")).strip()
            atxt = str(blk.get("answer", "")).strip()
            out.append(r"\needspace{4\baselineskip}")
            if qtxt:
                out.append(rf"\noindent\textbf{{Q:}} {format_rich_inline_latex(qtxt)}\par")
            if atxt:
                out.append(rf"\noindent\textbf{{Ans:}} {format_rich_inline_latex(atxt)}\par\vspace{{{par_space_pt}pt}}")
        elif btype == "table":
            rows = blk.get("rows") or []
            if rows:
                cols = max(len(r) for r in rows)
                col_spec = "|" + "l|" * cols
                out.append(r"\vspace{4pt}\begin{longtable}{" + col_spec + "}")
                out.append(r"\hline")
                for r_idx, row in enumerate(rows):
                    padded = list(row) + [""] * (cols - len(row))
                    cells = [
                        rf"\textbf{{{format_rich_inline_latex(str(c))}}}" if (r_idx == 0 and blk.get("has_header", True)) else format_rich_inline_latex(str(c))
                        for c in padded
                    ]
                    out.append(" & ".join(cells) + r" \\ \hline")
                    if r_idx == 0 and blk.get("has_header", True):
                        out.append(r"\endhead")
                out.append(r"\end{longtable}\vspace{4pt}")
        elif btype == "math":
            formula = str(blk.get("formula", "")).strip()
            if formula:
                if formula.startswith("$") or formula.startswith(r"\["):
                    out.append(formula + r"\par")
                else:
                    out.append(rf"\[ {formula} \]")
        elif btype == "note":
            ntxt = str(blk.get("text", "")).strip()
            if ntxt:
                out.append(
                    r"\vspace{4pt}\noindent\fbox{\parbox{\dimexpr\linewidth-2\fboxsep-2\fboxrule\relax}{"
                    rf"{format_rich_inline_latex(ntxt)}"
                    r"}}\par\vspace{4pt}"
                )
        elif btype == "divider":
            out.append(r"\par\vspace{4pt}\noindent\rule{\linewidth}{0.5pt}\par\vspace{4pt}")
        elif btype == "code" and exp_work_dir is not None:
            code_str = str(blk.get("code", ""))
            if code_str.strip():
                cf, eo, ec = prepare_code_file(code_str, exp_work_dir / f"inline_block_{idx}.txt")
                out.append(rf"\lstinputlisting[escapeinside={{{eo}}}{{{ec}}}]{{{cf.resolve().as_posix()}}}")
        elif btype == "image":
            img_path = str(blk.get("path", "")).strip()
            if img_path:
                p = Path(img_path).resolve().as_posix()
                w_pct = float(blk.get("width_pct", 80)) / 100.0
                out.append(rf"{{\centering\includegraphics[width={w_pct:.2f}\linewidth,keepaspectratio]{{{p}}}\par}}")

    out.append(r"\end{list}")
    return "\n".join(out)
