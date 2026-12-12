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


def _parse_css_style(style_str: str) -> dict[str, str]:
    res: dict[str, str] = {}
    for part in (style_str or "").split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            res[k.strip().lower()] = v.strip()
    return res


def _css_color_to_hex(val: str) -> str:
    val = (val or "").strip()
    if val.startswith("#") and len(val) == 7:
        return val[1:].upper()
    m = re.match(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", val, re.IGNORECASE)
    if m:
        r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return f"{r:02X}{g:02X}{b:02X}"
    return ""


def format_html_to_latex(
    html_str: str,
    section_cfg: dict[str, Any],
    global_cfg: dict[str, Any],
    base_dir: Path | None = None,
) -> str:
    """Convert Word-style rich-text HTML (paragraphs, headings, nested lists, inline styles, images, tables) to XeLaTeX."""
    from html.parser import HTMLParser
    from urllib.parse import parse_qs, unquote, urlparse

    if not html_str or not html_str.strip():
        return ""

    sizes = global_cfg.get("sizes", {})
    indent_in = float(section_cfg.get("indent_in", 0.5))
    font_pt = float(section_cfg.get("body_pt") or sizes.get("aim_pt", 12))
    leading_pt = float(section_cfg.get("line_spacing_pt") or sizes.get("aim_leading_pt", 16))
    par_space_pt = float(section_cfg.get("paragraph_spacing_pt", 2))
    align = section_cfg.get("body_alignment", "left")
    align_cmd = r"\centering" if align == "center" else (r"\raggedleft" if align == "right" else r"\justifying" if align == "justify" else r"\raggedright")
    body_font = (section_cfg.get("body_font") or "").strip()
    global_main_font = (global_cfg.get("fonts", {}).get("main") or "").strip()
    font_cmd = rf"\fontspec{{{body_font}}}" if (body_font and body_font != global_main_font) else ""

    class _Node:
        __slots__ = ("tag", "attrs", "css", "children", "text")

        def __init__(self, tag: str, attrs: dict[str, str] | None = None, css: dict[str, str] | None = None, text: str = "") -> None:
            self.tag = tag
            self.attrs = attrs or {}
            self.css = css or {}
            self.children: list[_Node] = []
            self.text = text

    class _DomBuilder(HTMLParser):
        _VOID_TAGS = frozenset({"br", "img", "hr", "meta", "link", "input"})

        def __init__(self) -> None:
            super().__init__(convert_charrefs=True)
            self.root = _Node("#root")
            self.stack: list[_Node] = [self.root]

        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            t = tag.lower()
            attr_map = {k.lower(): (v or "") for k, v in attrs}
            css = _parse_css_style(attr_map.get("style", ""))
            node = _Node(t, attr_map, css)
            self.stack[-1].children.append(node)
            if t not in self._VOID_TAGS:
                self.stack.append(node)

        def handle_endtag(self, tag: str) -> None:
            t = tag.lower()
            for i in range(len(self.stack) - 1, 0, -1):
                if self.stack[i].tag == t:
                    del self.stack[i:]
                    break

        def handle_data(self, data: str) -> None:
            if not data:
                return
            clean = data.replace("\r\n", "\n").replace("\u00a0", " ")
            if not clean.strip() and "\n" in clean:
                return
            self.stack[-1].children.append(_Node("#text", text=clean))

    builder = _DomBuilder()
    builder.feed(html_str)
    builder.close()

    _BLOCK_TAGS = frozenset({"p", "div", "h1", "h2", "h3", "h4", "blockquote", "ol", "ul", "table", "hr"})
    _INLINE_TAGS = frozenset({"#text", "b", "strong", "i", "em", "u", "span", "font", "a", "br", "code"})
    _HEADING_PTS = {"h1": font_pt + 4.0, "h2": font_pt + 2.5, "h3": font_pt + 1.5, "h4": font_pt + 0.5}

    def _has_content(node: _Node, include_lists: bool = True) -> bool:
        if node.tag == "#text":
            return bool(node.text.strip())
        if node.tag in ("img", "table", "hr"):
            return True
        if node.tag in ("ol", "ul"):
            if not include_lists:
                return False
            return any(_has_content(c, True) for c in node.children if c.tag in ("li", "ol", "ul"))
        return any(_has_content(c, include_lists) for c in node.children)

    def _has_only_br(nodes: list[_Node]) -> bool:
        has_br = False
        for n in nodes:
            if n.tag == "br":
                has_br = True
            elif n.tag == "#text" and not n.text.strip():
                continue
            elif _has_content(n, True):
                return False
        return has_br

    def _trim_trailing_br(nodes: list[_Node]) -> list[_Node]:
        res = list(nodes)
        while res and (res[-1].tag == "br" or (res[-1].tag == "#text" and not res[-1].text.strip())):
            res.pop()
        return res

    def _parse_pt_len(val: str) -> float:
        m = re.match(r"([\d.]+)\s*(pt|px|in)", val or "")
        if not m:
            return 0.0
        v = float(m.group(1))
        u = m.group(2)
        return v * 0.75 if u == "px" else (v * 72.0 if u == "in" else v)

    def _render_inline_node(node: _Node) -> str:
        if node.tag == "#text":
            return escape_latex_text(node.text)
        if node.tag == "br":
            return r"\leavevmode\\ "
        if node.tag == "img":
            raw_path = node.attrs.get("data-path", "").strip()
            if not raw_path:
                src = node.attrs.get("src", "")
                if "path=" in src:
                    qs = parse_qs(urlparse(src).query)
                    raw_path = unquote(qs.get("path", [""])[0])
            if raw_path:
                p = Path(raw_path)
                if not p.is_absolute() and base_dir is not None:
                    p = (base_dir / p).resolve()
                if p.exists():
                    w_pct = 0.85
                    mw = node.css.get("max-width", "") or node.css.get("width", "")
                    m_w = re.match(r"(\d+)\s*%", mw)
                    if m_w:
                        w_pct = max(0.2, min(1.0, int(m_w.group(1)) / 100.0))
                    return rf"\par\vspace{{4pt}}{{\centering\includegraphics[width={w_pct:.2f}\linewidth,keepaspectratio]{{{p.as_posix()}}}\par}}\vspace{{4pt}}"
            return ""
        inner = "".join(_render_inline_node(c) for c in node.children)
        if not inner:
            return ""
        if node.tag in ("b", "strong"):
            return rf"\textbf{{{inner}}}"
        if node.tag in ("i", "em"):
            return rf"\textit{{{inner}}}"
        if node.tag == "u":
            return rf"\underline{{{inner}}}"
        if node.tag == "a":
            return rf"{{\color[HTML]{{1D4ED8}}\underline{{{inner}}}}}"
        if node.tag in ("span", "font"):
            opens, closes = [], []
            fw = node.css.get("font-weight", "")
            if fw in ("bold", "700", "600"):
                opens.append(r"\textbf{"); closes.insert(0, "}")
            if node.css.get("font-style") == "italic":
                opens.append(r"\textit{"); closes.insert(0, "}")
            if "underline" in node.css.get("text-decoration", ""):
                opens.append(r"\underline{"); closes.insert(0, "}")
            col = _css_color_to_hex(node.css.get("color") or node.attrs.get("color", ""))
            if col:
                opens.append(rf"{{\color[HTML]{{{col}}}"); closes.insert(0, "}")
            bg = _css_color_to_hex(node.css.get("background-color", ""))
            if bg:
                opens.append(rf"\colorbox[HTML]{{{bg}}}{{"); closes.insert(0, "}")
            fs = node.css.get("font-size", "")
            m_fs = re.match(r"([\d.]+)\s*(pt|px)", fs)
            if m_fs:
                val = float(m_fs.group(1))
                pt = val * 0.75 if m_fs.group(2) == "px" else val
                opens.append(rf"{{\fontsize{{{pt:.1f}}}{{{pt + 4:.1f}}}\selectfont "); closes.insert(0, "}")
            ff = (node.css.get("font-family") or node.attrs.get("face", "")).split(",")[0].strip(" '\"")
            if ff:
                opens.append(rf"{{\fontspec{{{ff}}}"); closes.insert(0, "}")
            return "".join(opens) + inner + "".join(closes)
        return inner

    def _render_table(tbl: _Node) -> str:
        rows: list[list[str]] = []
        def _collect_rows(n: _Node) -> None:
            for c in n.children:
                if c.tag == "tr":
                    cur = []
                    for cell in c.children:
                        if cell.tag in ("td", "th"):
                            cur.append("".join(_render_inline_node(cc) for cc in cell.children).strip())
                    if cur:
                        rows.append(cur)
                elif c.tag in ("thead", "tbody", "tfoot"):
                    _collect_rows(c)
        _collect_rows(tbl)
        if not rows:
            return ""
        cols = max(len(r) for r in rows)
        col_spec = "|" + "l|" * cols
        parts = [r"\vspace{4pt}\begin{longtable}{" + col_spec + r"}\hline"]
        for ri, row in enumerate(rows):
            padded = list(row) + [""] * (cols - len(row))
            cells = [rf"\textbf{{{c}}}" if ri == 0 else c for c in padded]
            parts.append(" & ".join(cells) + r" \\ \hline")
            if ri == 0:
                parts.append(r"\endhead")
        parts.append(r"\end{longtable}\vspace{4pt}")
        return "\n".join(parts)

    def _render_list(list_node: _Node, depth: int) -> str:
        items = [c for c in list_node.children if c.tag in ("li", "ol", "ul") and _has_content(c, True)]
        if not items:
            return ""
        is_ol = list_node.tag == "ol"
        sep = "1pt" if depth > 0 else "1.5pt"
        if is_ol:
            ltype = list_node.attrs.get("type", "") or list_node.css.get("list-style-type", "")
            lbl = r"\Alph*." if ltype in ("A", "upper-alpha") else (r"\alph*." if ltype in ("a", "lower-alpha") else (r"\Roman*." if ltype in ("I", "upper-roman") else (r"\roman*." if ltype in ("i", "lower-roman") else r"\arabic*.")))
            env_open = rf"\begin{{enumerate}}[label={lbl}, leftmargin=0.25in, itemsep={sep}, parsep=0pt, topsep={sep}, partopsep=0pt]"
            env_close = r"\end{enumerate}"
        else:
            ltype = (list_node.attrs.get("type", "") or list_node.css.get("list-style-type", "")).lower()
            if not ltype:
                ltype = "circle" if depth > 0 else "disc"
            lbl = r"$\circ$" if ltype == "circle" else (r"\rule{0.75ex}{0.75ex}" if ltype == "square" else r"\textbullet")
            env_open = rf"\begin{{itemize}}[label={lbl}, leftmargin=0.25in, itemsep={sep}, parsep=0pt, topsep={sep}, partopsep=0pt]"
            env_close = r"\end{itemize}"

        parts = [env_open]
        for child in items:
            if child.tag in ("ol", "ul"):
                parts.append(r"\item[] " + _render_list(child, depth + 1) + "\n")
                continue
            has_own_content = _has_content(child, include_lists=False)
            if not has_own_content:
                sub_parts = [_render_list(sub, depth + 1) for sub in child.children if sub.tag in ("ol", "ul") and _has_content(sub, True)]
                if sub_parts:
                    parts.append(r"\item[] " + "".join(sub_parts) + "\n")
                continue
            li_parts = [r"\item "]
            # Render children of <li> preserving paragraphs and nested lists
            inline_buf: list[_Node] = []
            emitted_para_in_li = False
            def _flush_li_inline() -> None:
                nonlocal emitted_para_in_li
                trimmed = _trim_trailing_br(inline_buf)
                inline_buf.clear()
                txt = "".join(_render_inline_node(x) for x in trimmed)
                if txt.strip():
                    if emitted_para_in_li:
                        li_parts.append(r"\par ")
                    li_parts.append(txt)
                    emitted_para_in_li = True
            for lc in child.children:
                if lc.tag in ("ol", "ul"):
                    _flush_li_inline()
                    li_parts.append(_render_list(lc, depth + 1))
                elif lc.tag in ("p", "div", "h1", "h2", "h3", "h4"):
                    _flush_li_inline()
                    sub_trimmed = _trim_trailing_br(lc.children)
                    sub_txt = "".join(_render_inline_node(x) for x in sub_trimmed)
                    if sub_txt.strip():
                        if emitted_para_in_li:
                            li_parts.append(r"\par ")
                        if lc.tag.startswith("h"):
                            sub_txt = rf"\textbf{{{sub_txt}}}"
                        li_parts.append(sub_txt)
                        emitted_para_in_li = True
                elif lc.tag == "table":
                    _flush_li_inline()
                    li_parts.append(_render_table(lc))
                else:
                    inline_buf.append(lc)
            _flush_li_inline()
            li_parts.append("\n")
            parts.append("".join(li_parts))
        parts.append(env_close)
        return "".join(parts)

    def _render_block_sequence(nodes: list[_Node], depth: int = 0) -> str:
        parts: list[str] = []
        inline_buf: list[_Node] = []

        def _flush_inline_para() -> None:
            if not inline_buf:
                return
            if _has_only_br(inline_buf):
                inline_buf.clear()
                parts.append(rf"{{\mbox{{}}\par}}\vspace{{{par_space_pt:.1f}pt}}")
                return
            trimmed = _trim_trailing_br(inline_buf)
            inline_buf.clear()
            txt = "".join(_render_inline_node(x) for x in trimmed)
            if txt.strip():
                parts.append(rf"{{{txt}\par}}\vspace{{{par_space_pt:.1f}pt}}")

        for n in nodes:
            if n.tag in _INLINE_TAGS or n.tag not in _BLOCK_TAGS:
                inline_buf.append(n)
                continue
            _flush_inline_para()
            if n.tag == "hr":
                parts.append(r"\par\vspace{3pt}\noindent\rule{\linewidth}{0.4pt}\par\vspace{3pt}")
            elif n.tag in ("ol", "ul"):
                parts.append(_render_list(n, depth))
            elif n.tag == "table":
                parts.append(_render_table(n))
            elif n.tag == "blockquote":
                if not _has_content(n, True):
                    continue
                ml_pt = _parse_pt_len(n.css.get("margin-left") or n.css.get("padding-left") or "")
                skip_pt = ml_pt if ml_pt > 0 else 28.0
                inner = _render_block_sequence(n.children, depth)
                if inner.strip():
                    parts.append(rf"{{\addtolength{{\leftskip}}{{{skip_pt:.1f}pt}}{inner}}}")
            elif n.tag in ("p", "div", "h1", "h2", "h3", "h4"):
                # If block contains nested block tags (e.g. div wrapping p/ol/ul), recurse
                if any(c.tag in _BLOCK_TAGS for c in n.children):
                    ml_pt = _parse_pt_len(n.css.get("margin-left") or n.css.get("padding-left") or "")
                    inner = _render_block_sequence(n.children, depth)
                    if inner.strip():
                        if ml_pt > 0:
                            parts.append(rf"{{\addtolength{{\leftskip}}{{{ml_pt:.1f}pt}}{inner}}}")
                        else:
                            parts.append(inner)
                    continue
                if _has_only_br(n.children):
                    parts.append(rf"{{\mbox{{}}\par}}\vspace{{{par_space_pt:.1f}pt}}")
                    continue
                trimmed = _trim_trailing_br(n.children)
                txt = "".join(_render_inline_node(x) for x in trimmed)
                if not txt.strip():
                    continue
                ta = n.css.get("text-align", "")
                acmd = r"\centering " if ta == "center" else (r"\raggedleft " if ta == "right" else (r"\justifying " if ta == "justify" else ""))
                ml_pt = _parse_pt_len(n.css.get("margin-left") or n.css.get("padding-left") or "")
                ind_cmd = rf"\addtolength{{\leftskip}}{{{ml_pt:.1f}pt}}" if ml_pt > 0 else ""
                lh_cmd = ""
                lh_str = n.css.get("line-height", "")
                m_lh = re.match(r"([\d.]+)\s*(pt|px)?$", lh_str)
                if m_lh:
                    v = float(m_lh.group(1))
                    unit = m_lh.group(2) or ""
                    if unit == "pt":
                        lh_cmd = rf"\fontsize{{{font_pt}}}{{{v:.1f}}}\selectfont "
                    elif unit == "px":
                        lh_cmd = rf"\fontsize{{{font_pt}}}{{{v * 0.75:.1f}}}\selectfont "
                    elif 0.8 <= v <= 3.0:
                        lh_cmd = rf"\fontsize{{{font_pt}}}{{{font_pt * v:.1f}}}\selectfont "
                if n.tag in _HEADING_PTS:
                    hpt = _HEADING_PTS[n.tag]
                    txt = rf"{{\fontsize{{{hpt:.1f}}}{{{hpt + 4:.1f}}}\selectfont\textbf{{{txt}}}}}"
                mb_val = par_space_pt
                if n.css.get("margin-bottom"):
                    mb_val = _parse_pt_len(n.css.get("margin-bottom", ""))
                parts.append(f"{{{acmd}{lh_cmd}{ind_cmd}{txt}\\par}}\\vspace{{{mb_val:.1f}pt}}")

        _flush_inline_para()
        return "".join(parts)

    body_tex = _render_block_sequence(builder.root.children, 0)
    return (
        rf"\begin{{list}}{{}}{{\setlength{{\leftmargin}}{{{indent_in}in}}\setlength{{\itemindent}}{{0pt}}\setlength{{\parsep}}{{0pt}}\setlength{{\topsep}}{{0pt}}\setlength{{\partopsep}}{{0pt}}}}"
        rf"\item[] {font_cmd}\fontsize{{{font_pt}}}{{{leading_pt}}}\selectfont{align_cmd}"
        + body_tex
        + r"\end{list}"
    )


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


def _bullet_label_for_style(style: str, custom_sym: str = "") -> str:
    if style == "circle":
        return r"$\circ$"
    if style == "square":
        return r"$\blacksquare$"
    if style == "dash":
        return "--"
    if style == "custom" and custom_sym:
        return escape_latex_text(custom_sym)
    return r"\textbullet"


def _wrap_block_text_style(text_tex: str, blk_style: dict[str, Any], default_font_pt: float, default_leading_pt: float) -> str:
    """Apply per-block font, size, bold, italic, underline, and color to LaTeX text."""
    if not blk_style:
        return text_tex
    res = text_tex
    if blk_style.get("bold"):
        res = rf"\textbf{{{res}}}"
    if blk_style.get("italic"):
        res = rf"\textit{{{res}}}"
    if blk_style.get("underline"):
        res = rf"\underline{{{res}}}"
    color = str(blk_style.get("color") or "").strip().lstrip("#")
    if len(color) == 6 and all(c in "0123456789abcdefABCDEF" for c in color):
        res = rf"{{\color[HTML]{{{color.upper()}}}{res}}}"
    sz = blk_style.get("size_pt")
    lead = blk_style.get("line_spacing_pt") or (float(sz) + 4 if sz else default_leading_pt)
    font = str(blk_style.get("font") or "").strip()
    if font or sz:
        f_cmd = rf"\fontspec{{{font}}}" if font else ""
        s_cmd = rf"\fontsize{{{sz or default_font_pt}}}{{{lead}}}\selectfont "
        res = rf"{{{f_cmd}{s_cmd}{res}}}"
    return res


def format_blocks_latex(
    blocks: list[dict[str, Any]],
    section_cfg: dict[str, Any],
    global_cfg: dict[str, Any],
    exp_work_dir: Path | None = None,
) -> str:
    """Render structured content blocks (individual blocks + legacy list blocks) to XeLaTeX."""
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

    # Hierarchical stack for individual list item blocks: [("enum"|"item", style_key)]
    list_stack: list[tuple[str, str]] = []
    last_top_enum_count = 0

    def close_list_stack(target_depth: int = 0) -> None:
        while len(list_stack) > target_depth:
            kind, _ = list_stack.pop()
            out.append(r"\end{enumerate}" if kind == "enum" else r"\end{itemize}")

    for idx, blk in enumerate(blocks, start=1):
        btype = blk.get("type", "paragraph")
        bst = blk.get("style") or {}
        sb = bst.get("space_before_pt")
        sa = bst.get("space_after_pt")

        if btype in ("numbered_item", "bullet_item", "nested_numbered_item", "nested_bullet_item"):
            txt = str(blk.get("text", "")).strip()
            if not txt:
                continue
            body_tex = _wrap_block_text_style(format_rich_inline_latex(txt), bst, font_pt, leading_pt)
            is_nested = btype in ("nested_numbered_item", "nested_bullet_item")
            is_enum = btype in ("numbered_item", "nested_numbered_item")
            kind = "enum" if is_enum else "item"
            lstyle = blk.get("list_style", num_style) if is_enum else blk.get("bullet_style", "bullet")
            csym = blk.get("custom_symbol", "")
            restart = bool(blk.get("restart_numbering", False))
            cont_prev = bool(blk.get("continue_numbering", False))

            if not is_nested:
                close_list_stack(1)
                if restart or not list_stack or list_stack[0][0] != kind or (kind == "enum" and list_stack[0][1] != lstyle):
                    close_list_stack(0)
                    if is_enum:
                        lbl = _enum_label_for_style(lstyle, csym)
                        out.append(rf"\begin{{enumerate}}[label={lbl}, leftmargin=0.25in, itemsep={list_item_sep}pt, parsep=0pt, topsep=4pt]")
                        if cont_prev and not restart and last_top_enum_count > 0:
                            out.append(rf"\setcounter{{enumi}}{{{last_top_enum_count}}}")
                            last_top_enum_count = last_top_enum_count
                        else:
                            last_top_enum_count = 0
                    else:
                        lbl = _bullet_label_for_style(lstyle, csym)
                        out.append(rf"\begin{{itemize}}[label={lbl}, leftmargin=0.25in, itemsep={list_item_sep}pt, parsep=0pt, topsep=4pt]")
                    list_stack.append((kind, lstyle))
                if is_enum:
                    last_top_enum_count += 1
                out.append(rf"\item {body_tex}")
            else:
                if not list_stack:
                    out.append(rf"\begin{{itemize}}[label=\textbullet, leftmargin=0.25in, itemsep={list_item_sep}pt, parsep=0pt, topsep=4pt]")
                    list_stack.append(("item", "bullet"))
                if len(list_stack) < 2 or list_stack[1][0] != kind or list_stack[1][1] != lstyle:
                    close_list_stack(1)
                    if is_enum:
                        lbl = _enum_label_for_style(lstyle or "a", csym)
                        out.append(rf"\begin{{enumerate}}[label={lbl}, leftmargin=0.28in, itemsep=2pt, parsep=0pt, topsep=2pt]")
                    else:
                        lbl = _bullet_label_for_style(lstyle or "bullet", csym)
                        out.append(rf"\begin{{itemize}}[label={lbl}, leftmargin=0.28in, itemsep=2pt, parsep=0pt, topsep=2pt]")
                    list_stack.append((kind, lstyle))
                out.append(rf"\item {body_tex}")
            continue

        close_list_stack(0)
        if sb is not None and float(sb) > 0:
            out.append(rf"\vspace{{{float(sb)}pt}}")

        if btype in ("paragraph", "rich_text", "custom"):
            txt = blk.get("text", "").strip()
            if txt:
                b_align = bst.get("alignment")
                b_acmd = r"\centering " if b_align == "center" else (r"\raggedleft " if b_align == "right" else "")
                b_ind = bst.get("indent_in")
                ind_cmd = rf"\hspace*{{{float(b_ind)}in}}" if b_ind is not None and float(b_ind) > 0 else ""
                inner = _wrap_block_text_style(format_rich_inline_latex(txt), bst, font_pt, leading_pt)
                gap = float(sa) if sa is not None else par_space_pt
                out.append(rf"{{{b_acmd}{ind_cmd}{inner}\par}}\vspace{{{gap}pt}}")
        elif btype in ("heading", "subheading"):
            txt = blk.get("text", "").strip()
            if txt:
                h_style = dict(bst)
                h_style.setdefault("bold", True)
                if btype == "subheading":
                    h_style.setdefault("size_pt", font_pt)
                inner = _wrap_block_text_style(format_rich_inline_latex(txt), h_style, font_pt, leading_pt)
                gap = float(sa) if sa is not None else 2.0
                out.append(rf"\needspace{{3\baselineskip}}\noindent {inner}\par\nopagebreak[4]\vspace{{{gap}pt}}")
        elif btype == "blockquote":
            txt = blk.get("text", "").strip()
            if txt:
                inner = _wrap_block_text_style(format_rich_inline_latex(txt), bst, font_pt, leading_pt)
                out.append(
                    r"\vspace{4pt}\begin{list}{}{\setlength{\leftmargin}{0.25in}\setlength{\rightmargin}{0.2in}}"
                    rf"\item[] \textit{{{inner}}}"
                    r"\end{list}\vspace{4pt}"
                )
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

    close_list_stack(0)
    out.append(r"\end{list}")
    return "\n".join(out)


def _parse_css_style(style_str: str) -> dict[str, str]:
    res: dict[str, str] = {}
    for part in (style_str or "").split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            res[k.strip().lower()] = v.strip()
    return res


def _css_color_to_hex(val: str) -> str:
    val = (val or "").strip()
    if val.startswith("#") and len(val) == 7:
        return val[1:].upper()
    m = re.match(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", val, re.IGNORECASE)
    if m:
        r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return f"{r:02X}{g:02X}{b:02X}"
    return ""


def format_html_to_latex(
    html_str: str,
    section_cfg: dict[str, Any],
    global_cfg: dict[str, Any],
    base_dir: Path | None = None,
) -> str:
    """Convert Word-style rich-text HTML (paragraphs, headings, nested lists, inline styles, images, tables) to XeLaTeX."""
    from html.parser import HTMLParser
    from urllib.parse import parse_qs, unquote, urlparse

    if not html_str or not html_str.strip():
        return ""

    sizes = global_cfg.get("sizes", {})
    indent_in = float(section_cfg.get("indent_in", 0.5))
    font_pt = float(section_cfg.get("body_pt") or sizes.get("aim_pt", 12))
    leading_pt = float(section_cfg.get("line_spacing_pt") or sizes.get("aim_leading_pt", 16))
    par_space_pt = float(section_cfg.get("paragraph_spacing_pt", 2))
    align = section_cfg.get("body_alignment", "left")
    align_cmd = r"\centering" if align == "center" else (r"\raggedleft" if align == "right" else r"\justifying" if align == "justify" else r"\raggedright")
    body_font = (section_cfg.get("body_font") or "").strip()
    global_main_font = (global_cfg.get("fonts", {}).get("main") or "").strip()
    font_cmd = rf"\fontspec{{{body_font}}}" if (body_font and body_font != global_main_font) else ""

    class _Node:
        __slots__ = ("tag", "attrs", "css", "children", "text")

        def __init__(self, tag: str, attrs: dict[str, str] | None = None, css: dict[str, str] | None = None, text: str = "") -> None:
            self.tag = tag
            self.attrs = attrs or {}
            self.css = css or {}
            self.children: list[_Node] = []
            self.text = text

    class _DomBuilder(HTMLParser):
        _VOID_TAGS = frozenset({"br", "img", "hr", "meta", "link", "input"})

        def __init__(self) -> None:
            super().__init__(convert_charrefs=True)
            self.root = _Node("#root")
            self.stack: list[_Node] = [self.root]

        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            t = tag.lower()
            attr_map = {k.lower(): (v or "") for k, v in attrs}
            css = _parse_css_style(attr_map.get("style", ""))
            node = _Node(t, attr_map, css)
            self.stack[-1].children.append(node)
            if t not in self._VOID_TAGS:
                self.stack.append(node)

        def handle_endtag(self, tag: str) -> None:
            t = tag.lower()
            for i in range(len(self.stack) - 1, 0, -1):
                if self.stack[i].tag == t:
                    del self.stack[i:]
                    break

        def handle_data(self, data: str) -> None:
            if not data:
                return
            clean = data.replace("\r\n", "\n").replace("\u00a0", " ")
            if not clean.strip() and "\n" in clean:
                return
            self.stack[-1].children.append(_Node("#text", text=clean))

    builder = _DomBuilder()
    builder.feed(html_str)
    builder.close()

    _BLOCK_TAGS = frozenset({"p", "div", "h1", "h2", "h3", "h4", "blockquote", "ol", "ul", "table", "hr"})
    _INLINE_TAGS = frozenset({"#text", "b", "strong", "i", "em", "u", "span", "font", "a", "br", "code"})
    _HEADING_PTS = {"h1": font_pt + 4.0, "h2": font_pt + 2.5, "h3": font_pt + 1.5, "h4": font_pt + 0.5}

    def _has_content(node: _Node, include_lists: bool = True) -> bool:
        if node.tag == "#text":
            return bool(node.text.strip())
        if node.tag in ("img", "table", "hr"):
            return True
        if node.tag in ("ol", "ul"):
            if not include_lists:
                return False
            return any(_has_content(c, True) for c in node.children if c.tag in ("li", "ol", "ul"))
        return any(_has_content(c, include_lists) for c in node.children)

    def _has_only_br(nodes: list[_Node]) -> bool:
        has_br = False
        for n in nodes:
            if n.tag == "br":
                has_br = True
            elif n.tag == "#text" and not n.text.strip():
                continue
            elif _has_content(n, True):
                return False
        return has_br

    def _trim_trailing_br(nodes: list[_Node]) -> list[_Node]:
        res = list(nodes)
        while res and (res[-1].tag == "br" or (res[-1].tag == "#text" and not res[-1].text.strip())):
            res.pop()
        return res

    def _parse_pt_len(val: str) -> float:
        m = re.match(r"([\d.]+)\s*(pt|px|in)", val or "")
        if not m:
            return 0.0
        v = float(m.group(1))
        u = m.group(2)
        return v * 0.75 if u == "px" else (v * 72.0 if u == "in" else v)

    def _render_inline_node(node: _Node) -> str:
        if node.tag == "#text":
            return escape_latex_text(node.text)
        if node.tag == "br":
            return r"\leavevmode\\ "
        if node.tag == "img":
            raw_path = node.attrs.get("data-path", "").strip()
            if not raw_path:
                src = node.attrs.get("src", "")
                if "path=" in src:
                    qs = parse_qs(urlparse(src).query)
                    raw_path = unquote(qs.get("path", [""])[0])
            if raw_path:
                p = Path(raw_path)
                if not p.is_absolute() and base_dir is not None:
                    p = (base_dir / p).resolve()
                if p.exists():
                    w_pct = 0.85
                    mw = node.css.get("max-width", "") or node.css.get("width", "")
                    m_w = re.match(r"(\d+)\s*%", mw)
                    if m_w:
                        w_pct = max(0.2, min(1.0, int(m_w.group(1)) / 100.0))
                    return rf"\par\vspace{{4pt}}{{\centering\includegraphics[width={w_pct:.2f}\linewidth,keepaspectratio]{{{p.as_posix()}}}\par}}\vspace{{4pt}}"
            return ""
        inner = "".join(_render_inline_node(c) for c in node.children)
        if not inner:
            return ""
        if node.tag in ("b", "strong"):
            return rf"\textbf{{{inner}}}"
        if node.tag in ("i", "em"):
            return rf"\textit{{{inner}}}"
        if node.tag == "u":
            return rf"\underline{{{inner}}}"
        if node.tag == "a":
            return rf"{{\color[HTML]{{1D4ED8}}\underline{{{inner}}}}}"
        if node.tag in ("span", "font"):
            opens, closes = [], []
            fw = node.css.get("font-weight", "")
            if fw in ("bold", "700", "600"):
                opens.append(r"\textbf{"); closes.insert(0, "}")
            if node.css.get("font-style") == "italic":
                opens.append(r"\textit{"); closes.insert(0, "}")
            if "underline" in node.css.get("text-decoration", ""):
                opens.append(r"\underline{"); closes.insert(0, "}")
            col = _css_color_to_hex(node.css.get("color") or node.attrs.get("color", ""))
            if col:
                opens.append(rf"{{\color[HTML]{{{col}}}"); closes.insert(0, "}")
            bg = _css_color_to_hex(node.css.get("background-color", ""))
            if bg:
                opens.append(rf"\colorbox[HTML]{{{bg}}}{{"); closes.insert(0, "}")
            fs = node.css.get("font-size", "")
            m_fs = re.match(r"([\d.]+)\s*(pt|px)", fs)
            if m_fs:
                val = float(m_fs.group(1))
                pt = val * 0.75 if m_fs.group(2) == "px" else val
                opens.append(rf"{{\fontsize{{{pt:.1f}}}{{{pt + 4:.1f}}}\selectfont "); closes.insert(0, "}")
            ff = (node.css.get("font-family") or node.attrs.get("face", "")).split(",")[0].strip(" '\"")
            if ff:
                opens.append(rf"{{\fontspec{{{ff}}}"); closes.insert(0, "}")
            return "".join(opens) + inner + "".join(closes)
        return inner

    def _render_table(tbl: _Node) -> str:
        rows: list[list[str]] = []
        def _collect_rows(n: _Node) -> None:
            for c in n.children:
                if c.tag == "tr":
                    cur = []
                    for cell in c.children:
                        if cell.tag in ("td", "th"):
                            cur.append("".join(_render_inline_node(cc) for cc in cell.children).strip())
                    if cur:
                        rows.append(cur)
                elif c.tag in ("thead", "tbody", "tfoot"):
                    _collect_rows(c)
        _collect_rows(tbl)
        if not rows:
            return ""
        cols = max(len(r) for r in rows)
        col_spec = "|" + "l|" * cols
        parts = [r"\vspace{4pt}\begin{longtable}{" + col_spec + r"}\hline"]
        for ri, row in enumerate(rows):
            padded = list(row) + [""] * (cols - len(row))
            cells = [rf"\textbf{{{c}}}" if ri == 0 else c for c in padded]
            parts.append(" & ".join(cells) + r" \\ \hline")
            if ri == 0:
                parts.append(r"\endhead")
        parts.append(r"\end{longtable}\vspace{4pt}")
        return "\n".join(parts)

    def _render_list(list_node: _Node, depth: int) -> str:
        items = [c for c in list_node.children if c.tag in ("li", "ol", "ul") and _has_content(c, True)]
        if not items:
            return ""
        is_ol = list_node.tag == "ol"
        sep = "1pt" if depth > 0 else "1.5pt"
        if is_ol:
            ltype = list_node.attrs.get("type", "") or list_node.css.get("list-style-type", "")
            lbl = r"\Alph*." if ltype in ("A", "upper-alpha") else (r"\alph*." if ltype in ("a", "lower-alpha") else (r"\Roman*." if ltype in ("I", "upper-roman") else (r"\roman*." if ltype in ("i", "lower-roman") else r"\arabic*.")))
            env_open = rf"\begin{{enumerate}}[label={lbl}, leftmargin=0.25in, itemsep={sep}, parsep=0pt, topsep={sep}, partopsep=0pt]"
            env_close = r"\end{enumerate}"
        else:
            ltype = (list_node.attrs.get("type", "") or list_node.css.get("list-style-type", "")).lower()
            if not ltype:
                ltype = "circle" if depth > 0 else "disc"
            lbl = r"$\circ$" if ltype == "circle" else (r"\rule{0.75ex}{0.75ex}" if ltype == "square" else r"\textbullet")
            env_open = rf"\begin{{itemize}}[label={lbl}, leftmargin=0.25in, itemsep={sep}, parsep=0pt, topsep={sep}, partopsep=0pt]"
            env_close = r"\end{itemize}"

        parts = [env_open]
        for child in items:
            if child.tag in ("ol", "ul"):
                parts.append(r"\item[] " + _render_list(child, depth + 1) + "\n")
                continue
            has_own_content = _has_content(child, include_lists=False)
            if not has_own_content:
                sub_parts = [_render_list(sub, depth + 1) for sub in child.children if sub.tag in ("ol", "ul") and _has_content(sub, True)]
                if sub_parts:
                    parts.append(r"\item[] " + "".join(sub_parts) + "\n")
                continue
            li_parts = [r"\item "]
            # Render children of <li> preserving paragraphs and nested lists
            inline_buf: list[_Node] = []
            emitted_para_in_li = False
            def _flush_li_inline() -> None:
                nonlocal emitted_para_in_li
                trimmed = _trim_trailing_br(inline_buf)
                inline_buf.clear()
                txt = "".join(_render_inline_node(x) for x in trimmed)
                if txt.strip():
                    if emitted_para_in_li:
                        li_parts.append(r"\par ")
                    li_parts.append(txt)
                    emitted_para_in_li = True
            for lc in child.children:
                if lc.tag in ("ol", "ul"):
                    _flush_li_inline()
                    li_parts.append(_render_list(lc, depth + 1))
                elif lc.tag in ("p", "div", "h1", "h2", "h3", "h4"):
                    _flush_li_inline()
                    sub_trimmed = _trim_trailing_br(lc.children)
                    sub_txt = "".join(_render_inline_node(x) for x in sub_trimmed)
                    if sub_txt.strip():
                        if emitted_para_in_li:
                            li_parts.append(r"\par ")
                        if lc.tag.startswith("h"):
                            sub_txt = rf"\textbf{{{sub_txt}}}"
                        li_parts.append(sub_txt)
                        emitted_para_in_li = True
                elif lc.tag == "table":
                    _flush_li_inline()
                    li_parts.append(_render_table(lc))
                else:
                    inline_buf.append(lc)
            _flush_li_inline()
            li_parts.append("\n")
            parts.append("".join(li_parts))
        parts.append(env_close)
        return "".join(parts)

    def _render_block_sequence(nodes: list[_Node], depth: int = 0) -> str:
        parts: list[str] = []
        inline_buf: list[_Node] = []

        def _flush_inline_para() -> None:
            if not inline_buf:
                return
            if _has_only_br(inline_buf):
                inline_buf.clear()
                parts.append(rf"{{\mbox{{}}\par}}\vspace{{{par_space_pt:.1f}pt}}")
                return
            trimmed = _trim_trailing_br(inline_buf)
            inline_buf.clear()
            txt = "".join(_render_inline_node(x) for x in trimmed)
            if txt.strip():
                parts.append(rf"{{{txt}\par}}\vspace{{{par_space_pt:.1f}pt}}")

        for n in nodes:
            if n.tag in _INLINE_TAGS or n.tag not in _BLOCK_TAGS:
                inline_buf.append(n)
                continue
            _flush_inline_para()
            if n.tag == "hr":
                parts.append(r"\par\vspace{3pt}\noindent\rule{\linewidth}{0.4pt}\par\vspace{3pt}")
            elif n.tag in ("ol", "ul"):
                parts.append(_render_list(n, depth))
            elif n.tag == "table":
                parts.append(_render_table(n))
            elif n.tag == "blockquote":
                if not _has_content(n, True):
                    continue
                ml_pt = _parse_pt_len(n.css.get("margin-left") or n.css.get("padding-left") or "")
                skip_pt = ml_pt if ml_pt > 0 else 28.0
                inner = _render_block_sequence(n.children, depth)
                if inner.strip():
                    parts.append(rf"{{\addtolength{{\leftskip}}{{{skip_pt:.1f}pt}}{inner}}}")
            elif n.tag in ("p", "div", "h1", "h2", "h3", "h4"):
                # If block contains nested block tags (e.g. div wrapping p/ol/ul), recurse
                if any(c.tag in _BLOCK_TAGS for c in n.children):
                    ml_pt = _parse_pt_len(n.css.get("margin-left") or n.css.get("padding-left") or "")
                    inner = _render_block_sequence(n.children, depth)
                    if inner.strip():
                        if ml_pt > 0:
                            parts.append(rf"{{\addtolength{{\leftskip}}{{{ml_pt:.1f}pt}}{inner}}}")
                        else:
                            parts.append(inner)
                    continue
                if _has_only_br(n.children):
                    parts.append(rf"{{\mbox{{}}\par}}\vspace{{{par_space_pt:.1f}pt}}")
                    continue
                trimmed = _trim_trailing_br(n.children)
                txt = "".join(_render_inline_node(x) for x in trimmed)
                if not txt.strip():
                    continue
                ta = n.css.get("text-align", "")
                acmd = r"\centering " if ta == "center" else (r"\raggedleft " if ta == "right" else (r"\justifying " if ta == "justify" else ""))
                ml_pt = _parse_pt_len(n.css.get("margin-left") or n.css.get("padding-left") or "")
                ind_cmd = rf"\addtolength{{\leftskip}}{{{ml_pt:.1f}pt}}" if ml_pt > 0 else ""
                lh_cmd = ""
                lh_str = n.css.get("line-height", "")
                m_lh = re.match(r"([\d.]+)\s*(pt|px)?$", lh_str)
                if m_lh:
                    v = float(m_lh.group(1))
                    unit = m_lh.group(2) or ""
                    if unit == "pt":
                        lh_cmd = rf"\fontsize{{{font_pt}}}{{{v:.1f}}}\selectfont "
                    elif unit == "px":
                        lh_cmd = rf"\fontsize{{{font_pt}}}{{{v * 0.75:.1f}}}\selectfont "
                    elif 0.8 <= v <= 3.0:
                        lh_cmd = rf"\fontsize{{{font_pt}}}{{{font_pt * v:.1f}}}\selectfont "
                if n.tag in _HEADING_PTS:
                    hpt = _HEADING_PTS[n.tag]
                    txt = rf"{{\fontsize{{{hpt:.1f}}}{{{hpt + 4:.1f}}}\selectfont\textbf{{{txt}}}}}"
                mb_val = par_space_pt
                if n.css.get("margin-bottom"):
                    mb_val = _parse_pt_len(n.css.get("margin-bottom", ""))
                parts.append(f"{{{acmd}{lh_cmd}{ind_cmd}{txt}\\par}}\\vspace{{{mb_val:.1f}pt}}")

        _flush_inline_para()
        return "".join(parts)

    body_tex = _render_block_sequence(builder.root.children, 0)
    return (
        rf"\begin{{list}}{{}}{{\setlength{{\leftmargin}}{{{indent_in}in}}\setlength{{\itemindent}}{{0pt}}\setlength{{\parsep}}{{0pt}}\setlength{{\topsep}}{{0pt}}\setlength{{\partopsep}}{{0pt}}}}"
        rf"\item[] {font_cmd}\fontsize{{{font_pt}}}{{{leading_pt}}}\selectfont{align_cmd}"
        + body_tex
        + r"\end{list}"
    )
