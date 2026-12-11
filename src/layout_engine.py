"""Two-pass LaTeX layout engine with full user-configurable document settings."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any

import fitz
from PIL import Image

from .compiler import compile_tex
from .config import load_config
from .latex_utils import escape_latex_text, format_aim_latex, format_blocks_latex, format_html_to_latex, prepare_code_file
from .models import Experiment, OutputItem

_PAPER_DIMS_MM: dict[str, tuple[float, float]] = {
    "a4paper": (210.0, 297.0),
    "letterpaper": (215.9, 279.4),
    "legalpaper": (215.9, 355.6),
    "a5paper": (148.0, 210.0),
}


def _tex_path_str(path: Path) -> str:
    return path.resolve().as_posix()


def _render_template(template_text: str, mapping: dict[str, str]) -> str:
    result = template_text
    for key, val in mapping.items():
        result = result.replace(f"@@{key}@@", val)
    return result


def _paper_dimensions_mm(config: dict[str, Any]) -> tuple[float, float]:
    paper = config.get("paper", "a4paper")
    w, h = _PAPER_DIMS_MM.get(paper, (210.0, 297.0))
    if config.get("orientation", "portrait") == "landscape":
        return h, w
    return w, h


def _paper_geometry_opt(config: dict[str, Any]) -> str:
    paper = config.get("paper", "a4paper")
    if config.get("orientation", "portrait") == "landscape":
        return f"{paper}, landscape"
    return paper


def _apply_cap(text: str, mode: str) -> str:
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    return text


def _align_cmd(align: str) -> str:
    if align == "center":
        return r"\centering"
    if align == "right":
        return r"\raggedleft"
    return r"\raggedright"


def _hex_to_xcolor(name: str, hex_str: str) -> str:
    cleaned = hex_str.strip().lstrip("#")
    if len(cleaned) == 6 and all(c in "0123456789abcdefABCDEF" for c in cleaned):
        return rf"\definecolor{{{name}}}{{HTML}}{{{cleaned.upper()}}}"
    return ""


def _build_color_defs(config: dict[str, Any]) -> str:
    pd = config.get("page_design", {})
    defs: list[str] = []
    if pd.get("code_bg_color"):
        c = _hex_to_xcolor("codebg", pd["code_bg_color"])
        if c:
            defs.append(c)
    if pd.get("background_color"):
        c = _hex_to_xcolor("pagebg", pd["background_color"])
        if c:
            defs.append(c)
    return "\n".join(defs)


def _build_preamble_common(templates_dir: Path, config: dict[str, Any]) -> str:
    tpl = (templates_dir / "preamble_common.tex").read_text(encoding="utf-8")
    fonts = config["fonts"]
    pd = config.get("page_design", {})
    main_font = fonts.get("main", "Times New Roman")
    code_font = fonts.get("code") or main_font
    heading_font = fonts.get("heading") or main_font
    footer_font = fonts.get("footer", "Calibri")

    lst_extra_parts: list[str] = []
    if pd.get("code_show_line_numbers"):
        lst_extra_parts.append("numbers=left")
        lst_extra_parts.append(r"numberstyle=\tiny\color{gray}")
        lst_extra_parts.append("numbersep=6pt")
    frame = pd.get("code_frame", "none")
    if frame in ("single", "leftline"):
        lst_extra_parts.append(f"frame={frame}")
        lst_extra_parts.append("framerule=0.5pt")
        lst_extra_parts.append("rulecolor=\\color{gray!50}")
    if pd.get("code_bg_color") and _hex_to_xcolor("codebg", pd["code_bg_color"]):
        lst_extra_parts.append("backgroundcolor=\\color{codebg}")
    lst_extra = (",\n  " + ",\n  ".join(lst_extra_parts)) if lst_extra_parts else ""

    return _render_template(
        tpl,
        {
            "PAPER_GEOMETRY": _paper_geometry_opt(config),
            "TOP_MM": str(config["margins"]["top_mm"]),
            "BOTTOM_MM": str(config["margins"]["bottom_mm"]),
            "LEFT_MM": str(config["margins"]["left_mm"]),
            "RIGHT_MM": str(config["margins"]["right_mm"]),
            "FOOTSKIP_PT": str(config["margins"]["footskip_pt"]),
            "MAIN_FONT": main_font,
            "CODE_FONT": code_font,
            "HEADING_FONT": heading_font,
            "FOOTER_FONT": footer_font,
            "PARSKIP_PT": str(pd.get("paragraph_spacing_pt", 0)),
            "COLOR_DEFS": _build_color_defs(config),
            "CODE_PT": str(config["sizes"]["code_pt"]),
            "CODE_LEADING_PT": str(config["sizes"]["code_leading_pt"]),
            "TAB_SIZE": str(config["layout"]["tab_size"]),
            "LST_EXTRA": lst_extra,
        },
    )


def format_experiment_number(
    exp: Experiment,
    seq_idx: int,
    cycle_seq_idx: int,
    config: dict[str, Any],
) -> str:
    """Format the experiment/program number according to user numbering settings."""
    num_cfg = config.get("numbering", {})
    mode = num_cfg.get("mode", "manual")
    scope = num_cfg.get("scope", "continuous")
    if mode == "auto":
        raw_num = cycle_seq_idx if scope == "per_cycle" else seq_idx
    else:
        raw_num = exp.experiment

    pad = int(num_cfg.get("zero_pad", 0) or 0)
    num_str = str(raw_num).zfill(pad) if pad > 0 else str(raw_num)

    if num_cfg.get("include_cycle_in_number"):
        sep = num_cfg.get("cycle_separator", ".")
        num_str = f"{exp.cycle}{sep}{num_str}"

    prefix = num_cfg.get("prefix", "")
    return f"{prefix}{num_str}"


def _ensure_raster_image(path_str: str) -> Path:
    """Convert SVG/SVGXML images to PNG on the fly so Pillow and XeLaTeX can embed them."""
    p = Path(path_str)
    if p.suffix.lower() in (".svg", ".svgxml") and p.exists():
        png_path = p.with_suffix(".png")
        if not png_path.exists():
            with fitz.open(stream=p.read_bytes(), filetype="svg") as svg_doc:
                svg_doc[0].get_pixmap(dpi=200).save(str(png_path))
        return png_path
    return p


def _measure_output_block_mm(
    item: OutputItem,
    content_width_mm: float,
    max_single_h_mm: float,
    scale_factor: float = 1.0,
) -> tuple[float, float, float]:
    """Return (render_width_mm, render_height_mm, caption_extra_mm)."""
    raster_path = _ensure_raster_image(item.path)
    with Image.open(raster_path) as img:
        px_w, px_h = img.size
    if px_w <= 0 or px_h <= 0:
        px_w, px_h = 800, 600

    target_w = content_width_mm * scale_factor
    natural_h = target_w * (px_h / px_w)
    if natural_h > max_single_h_mm:
        natural_h = max_single_h_mm
        target_w = natural_h * (px_w / px_h)

    caption_mm = 10.0 if item.caption.strip() else 0.0
    return target_w, natural_h, caption_mm


def _pack_outputs_into_pages(
    outputs: list[OutputItem],
    config: dict[str, Any],
) -> list[tuple[list[tuple[OutputItem, float, float]], bool]]:
    """Group output screenshots into pages according to output_placement setting."""
    if not outputs:
        return []

    page_w_mm, page_h_mm = _paper_dimensions_mm(config)
    margins = config["margins"]
    layout = config["layout"]
    pd = config.get("page_design", {})
    arr = config.get("arrangement", {})
    placement = arr.get("output_placement", "auto_pack")

    width_pct = max(25.0, min(100.0, float(pd.get("image_max_width_pct", 100)))) / 100.0
    content_w_mm = (page_w_mm - float(margins["left_mm"]) - float(margins["right_mm"])) * width_pct
    first_avail_mm = (
        page_h_mm
        - float(margins["top_mm"])
        - float(margins["bottom_mm"])
        - float(layout["output_top_space_mm"])
        - 18.0
    )
    cont_avail_mm = (
        page_h_mm
        - float(margins["top_mm"])
        - float(margins["bottom_mm"])
        - float(layout["output_cont_top_space_mm"])
        - 10.0
    )
    max_single_h = min(float(layout["output_max_single_height_mm"]), max(60.0, cont_avail_mm - 10.0))
    gap_mm = float(layout["output_image_gap_mm"])

    pages: list[tuple[list[tuple[OutputItem, float, float]], bool]] = []
    idx = 0
    is_first = True

    if placement == "one_per_page":
        for item in outputs:
            avail_mm = first_avail_mm if is_first else cont_avail_mm
            w_mm, h_mm, _ = _measure_output_block_mm(item, content_w_mm, min(avail_mm - 12.0, max_single_h), 1.0)
            pages.append(([(item, w_mm, h_mm)], is_first))
            is_first = False
        return pages

    while idx < len(outputs):
        avail_mm = first_avail_mm if is_first else cont_avail_mm
        chosen_group: list[tuple[OutputItem, float, float]] | None = None
        counts = (4, 3, 2) if placement == "multiple_per_page" else (3, 2)
        scales = (1.0, 0.9, 0.8, 0.7, 0.6) if placement in ("multiple_per_page", "auto_resize") else (1.0, 0.92, 0.85, 0.78)
        for count in counts:
            if idx + count > len(outputs):
                continue
            subset = outputs[idx : idx + count]
            for scale in scales:
                measured = [
                    _measure_output_block_mm(it, content_w_mm, max_single_h, scale)
                    for it in subset
                ]
                total_h = sum(h + cap for (_, h, cap) in measured) + gap_mm * (count - 1)
                if total_h <= avail_mm:
                    chosen_group = [(subset[k], measured[k][0], measured[k][1]) for k in range(count)]
                    break
            if chosen_group is not None:
                break

        if chosen_group is None:
            single = outputs[idx]
            w_mm, h_mm, _ = _measure_output_block_mm(single, content_w_mm, min(avail_mm - 12.0, max_single_h), 1.0)
            chosen_group = [(single, w_mm, h_mm)]

        pages.append((chosen_group, is_first))
        idx += len(chosen_group)
        is_first = False

    return pages


def _build_outputs_inner_chunks(
    outputs: list[OutputItem],
    config: dict[str, Any],
    inline: bool = False,
    output_html: str = "",
) -> list[str]:
    layout = config["layout"]
    sizes = config["sizes"]
    headings = config.get("headings", {})
    pd = config.get("page_design", {})
    out_heading_raw = headings.get("output_heading", "OUTPUT:")
    out_heading = escape_latex_text(_apply_cap(out_heading_raw, headings.get("output_heading_capitalization", "upper")))
    out_align = _align_cmd(headings.get("output_heading_alignment", pd.get("heading_alignment", "left")))
    img_align = _align_cmd(pd.get("image_alignment", "center"))

    chunks: list[str] = []
    has_html = bool(output_html and output_html.strip())

    if has_html:
        if not inline:
            chunks.append(rf"\vspace*{{{layout['output_top_space_mm']}mm}}")
        if out_heading:
            chunks.append(
                rf"{{\noindent{out_align}\headingfont\fontsize{{{sizes['section_heading_pt']}}}{{18}}\selectfont\bfseries {out_heading}\par}}\vspace{{4pt}}"
            )
        chunks.append(format_html_to_latex(output_html, {"indent_in": 0.25, "body_pt": sizes.get("aim_pt", 12)}, config, base_dir=Path.cwd()))
        if outputs:
            chunks.append(r"\vspace{8pt}")

    pages = _pack_outputs_into_pages(outputs, config)
    for page_idx, (items, is_first) in enumerate(pages):
        if page_idx > 0:
            chunks.append(r"\newpage")
        if not inline and not has_html:
            top_space = layout["output_top_space_mm"] if is_first else layout["output_cont_top_space_mm"]
            chunks.append(rf"\vspace*{{{top_space}mm}}")
        if is_first and out_heading and not has_html:
            chunks.append(
                rf"{{\noindent{out_align}\headingfont\fontsize{{{sizes['section_heading_pt']}}}{{18}}\selectfont\bfseries {out_heading}\par}}\vspace{{6pt}}"
            )

        for item_idx, (item, w_mm, h_mm) in enumerate(items):
            if item_idx > 0:
                chunks.append(rf"\vspace{{{layout['output_image_gap_mm']}mm}}")
            cap = escape_latex_text(item.caption.strip())
            img_path = _tex_path_str(_ensure_raster_image(item.path))
            if cap and item.caption_position == "above":
                chunks.append(
                    rf"\noindent{{\fontsize{{{sizes['sub_heading_pt']}}}{{16}}\selectfont\bfseries\underline{{{cap}}}}}\par\vspace{{4pt}}"
                )
            if inline:
                # Slightly more compact height for inline mode so it fits nicely with code
                w_mm *= 0.92
                h_mm *= 0.92
            chunks.append(
                rf"{{{img_align}\includegraphics[width={w_mm:.2f}mm,height={h_mm:.2f}mm,keepaspectratio]{{{img_path}}}\par}}"
            )
            if cap and item.caption_position == "below":
                chunks.append(
                    rf"\vspace{{4pt}}\noindent{{\fontsize{{{sizes['sub_heading_pt']}}}{{16}}\selectfont\bfseries {cap}}}\par"
                )
    return chunks


def _build_outputs_tex(
    exp: Experiment,
    templates_dir: Path,
    preamble_common: str,
    config: dict[str, Any],
) -> str:
    tpl = (templates_dir / "experiment_outputs.tex.tpl").read_text(encoding="utf-8")
    chunks = _build_outputs_inner_chunks(exp.outputs, config, inline=False, output_html=exp.output_html)
    return _render_template(
        tpl,
        {
            "PAPER_DOC_OPT": config.get("paper", "a4paper"),
            "PREAMBLE_COMMON": preamble_common,
            "OUTPUT_PAGES_CONTENT": "\n".join(chunks),
        },
    )


def _render_section_heading_tex(sec: dict[str, Any], config: dict[str, Any], emit_needspace: bool = True) -> str:
    sizes = config["sizes"]
    pd = config.get("page_design", {})
    label = escape_latex_text(_apply_cap(sec.get("label", ""), sec.get("capitalization", "upper")))
    size_pt = sec.get("size_pt") or sizes["section_heading_pt"]
    leading = float(size_pt) + 4
    weight_cmd = r"\bfseries" if sec.get("weight", "bold") == "bold" else r"\mdseries"
    align = _align_cmd(sec.get("alignment") or pd.get("heading_alignment", "left"))
    font_name = sec.get("font") or config["fonts"].get("heading") or ""
    font_cmd = rf"\fontspec{{{font_name}}}" if font_name else r"\headingfont"
    sb = float(sec.get("space_before_pt", 0))
    sa = float(sec.get("space_after_pt", 2))
    parts: list[str] = []
    if sec.get("page_break_before"):
        parts.append(r"\newpage")
    elif emit_needspace:
        parts.append(r"\needspace{3.5\baselineskip}")
    if sb > 0:
        parts.append(rf"\vspace{{{sb}pt}}")
    parts.append(
        rf"{{{align}\noindent{font_cmd}\fontsize{{{size_pt}}}{{{leading}}}\selectfont{weight_cmd} {label}\par\nopagebreak[4]}}"
    )
    if sa > 0:
        parts.append(rf"\vspace{{{sa}pt}}\nopagebreak[4]")
    return "\n".join(parts)


def _build_writeup_tex(
    exp: Experiment,
    seq_idx: int,
    cycle_seq_idx: int,
    exp_work_dir: Path,
    templates_dir: Path,
    preamble_common: str,
    config: dict[str, Any],
    inline_outputs: bool = False,
    outputs_first: bool = False,
) -> str:
    tpl = (templates_dir / "experiment_writeup.tex.tpl").read_text(encoding="utf-8")
    sizes = config["sizes"]
    layout = config["layout"]
    headings = config.get("headings", {})
    num_cfg = config.get("numbering", {})
    pd = config.get("page_design", {})
    cycle_layout = config.get("cycle_layout", {})
    manual = exp.manual_layout or {}
    is_manual = config.get("arrangement", {}).get("layout_mode") == "manual"

    # Meta lines (Cycle, Date, Experiment/Program Number)
    meta_lines: list[str] = []
    date_label = escape_latex_text(headings.get("date_label", "Date"))
    date_part = rf"\hfill {date_label}: {escape_latex_text(exp.date)}" if exp.date else ""

    show_cycle_meta = num_cfg.get("show_cycle_on_meta", True) and cycle_layout.get("show_cycle_on_every_page", True)
    cycle_meta_label = escape_latex_text(headings.get("cycle_meta_label", "Lab Cycle"))

    formatted_num = format_experiment_number(exp, seq_idx, cycle_seq_idx, config)
    num_label = escape_latex_text(num_cfg.get("label", "Experiment"))

    if show_cycle_meta:
        meta_lines.append(
            rf"\noindent{{\fontsize{{{sizes['meta_pt']}}}{{16}}\selectfont {cycle_meta_label}: {exp.cycle}{date_part}}}\par"
        )
        if num_cfg.get("show_meta_line", True):
            meta_lines.append(
                rf"\noindent{{\fontsize{{{sizes['meta_pt']}}}{{16}}\selectfont {num_label}: {escape_latex_text(formatted_num)}}}\par"
            )
    elif num_cfg.get("show_meta_line", True):
        meta_lines.append(
            rf"\noindent{{\fontsize{{{sizes['meta_pt']}}}{{16}}\selectfont {num_label}: {escape_latex_text(formatted_num)}{date_part}}}\par"
        )
    elif date_part:
        meta_lines.append(
            rf"\noindent{{\fontsize{{{sizes['meta_pt']}}}{{16}}\selectfont {date_label}: {escape_latex_text(exp.date)}}}\par"
        )

    title_raw = exp.title.upper() if layout.get("uppercase_title", True) else exp.title
    if num_cfg.get("title_with_number"):
        title_raw = f"{formatted_num}. {title_raw}"
    title_align = _align_cmd(pd.get("title_alignment", "center"))
    title_block = (
        rf"\vspace{{8pt}}"
        f"\n{{{title_align}\\headingfont\\fontsize{{{sizes['exp_title_pt']}}}{{20}}\\selectfont\\bfseries {escape_latex_text(title_raw)}\\par}}"
        r"\vspace{6pt}"
    )

    body_parts: list[str] = meta_lines + [title_block]
    if exp.experiment_desc_html and exp.experiment_desc_html.strip():
        body_parts.append(format_html_to_latex(exp.experiment_desc_html, {"indent_in": 0.25, "body_pt": sizes.get("aim_pt", 12)}, config))
        body_parts.append(r"\vspace{4pt}")

    if inline_outputs and outputs_first and exp.outputs:
        body_parts.extend(_build_outputs_inner_chunks(exp.outputs, config, inline=True))
        body_parts.append(r"\vspace{8pt}")

    sections = headings.get("sections", [])
    for sec in sections:
        if not sec.get("enabled", True):
            continue
        sec_id = sec.get("id", "")
        if sec_id == "aim":
            if is_manual and manual.get("page_break_before_aim"):
                body_parts.append(r"\newpage")
            aim_html = (exp.aim_html or "").strip()
            aim_blocks = (exp.content_blocks or {}).get("aim")
            if not aim_html and not aim_blocks and not exp.aim.strip():
                continue
            merged_aim_sec = {**sec, **(exp.aim_style or {})}
            body_parts.append(_render_section_heading_tex(merged_aim_sec, config))
            if aim_html:
                body_parts.append(format_html_to_latex(aim_html, merged_aim_sec, config))
            elif aim_blocks:
                body_parts.append(format_blocks_latex(aim_blocks, merged_aim_sec, config, exp_work_dir=exp_work_dir))
            else:
                indent_in = float(merged_aim_sec.get("indent_in", layout["aim_indent_in"]))
                body_parts.append(
                    format_aim_latex(
                        exp.aim,
                        indent_in=indent_in,
                        font_pt=float(merged_aim_sec.get("body_pt") or sizes["aim_pt"]),
                        leading_pt=float(merged_aim_sec.get("line_spacing_pt") or sizes["aim_leading_pt"]),
                        style_opts=merged_aim_sec,
                    )
                )
        elif sec_id == "program":
            if is_manual and manual.get("page_break_before_program"):
                body_parts.append(r"\newpage")
            prog_notes = (exp.program_notes_html or "").strip()
            if not exp.program and not prog_notes:
                continue
            body_parts.append(_render_section_heading_tex(sec, config))
            if prog_notes:
                body_parts.append(format_html_to_latex(prog_notes, {"indent_in": 0.25, "body_pt": sizes.get("aim_pt", 12)}, config))
                if exp.program:
                    body_parts.append(r"\vspace{4pt}")
            for idx, block in enumerate(exp.program, start=1):
                if block.filename:
                    if idx > 1:
                        body_parts.append(r"\vspace{4pt}")
                    fname_tex = escape_latex_text(block.filename)
                    body_parts.append(
                        rf"\noindent{{\fontsize{{{sizes['sub_heading_pt']}}}{{16}}\selectfont\bfseries\underline{{{fname_tex}}}}}\par\vspace{{2pt}}"
                    )
                code_file, esc_open, esc_close = prepare_code_file(
                    block.code,
                    exp_work_dir / f"code_{idx}.txt",
                )
                body_parts.append(
                    rf"\lstinputlisting[escapeinside={{{esc_open}}}{{{esc_close}}}]{{{_tex_path_str(code_file)}}}"
                )
        elif sec_id == "result":
            if is_manual and manual.get("page_break_before_result"):
                body_parts.append(r"\newpage")
            result_text = exp.result.strip() or config["defaults"]["result_text"]
            if not result_text:
                continue
            indent_in = float(sec.get("indent_in", layout["result_indent_in"]))
            res_pt = float(sec.get("body_pt") or sizes["result_pt"])
            res_lead = float(sec.get("line_spacing_pt") or sizes["result_leading_pt"])

            # Check if any enabled section with content follows RESULT
            later_secs = [s for s in sections[sections.index(sec) + 1 :] if s.get("enabled", True)]
            has_following = any(
                (s.get("id") == "aim" and (exp.aim.strip() or exp.aim_html.strip()))
                or (s.get("id") == "program" and exp.program)
                or ((exp.custom_sections or {}).get(s.get("id", ""), "").strip())
                or ((exp.content_blocks or {}).get(s.get("id", "")))
                for s in later_secs
            )
            is_multi_para = "\n" in result_text.strip()

            # Use compact space_before so RESULT fits naturally on the current page when space permits
            res_sec = dict(sec)
            res_sec["space_before_pt"] = min(float(sec.get("space_before_pt", 6)), 6.0)
            heading_tex = _render_section_heading_tex(res_sec, config, emit_needspace=False)

            first_para = result_text.strip().split("\n")[0]
            est_lines = max(1, (len(first_para) // 72) + 1)
            need_pt = 22.0 + (est_lines * res_lead) + 4.0

            if is_multi_para or has_following:
                # Multi-paragraph or followed by another section: keep heading with first paragraph, let rest flow
                body_parts.append(rf"\needspace{{{need_pt:.1f}pt}}")
                body_parts.append(heading_tex)
                body_parts.append(
                    format_aim_latex(
                        result_text,
                        indent_in=indent_in,
                        font_pt=res_pt,
                        leading_pt=res_lead,
                        style_opts=res_sec,
                    )
                )
            else:
                res_body = (
                    rf"\noindent\hspace*{{{indent_in}in}}\parbox[t]{{\dimexpr\textwidth-{indent_in}in\relax}}{{%"
                    f"\n  \\raggedright\\fontsize{{{res_pt}}}{{{res_lead}}}\\selectfont {escape_latex_text(result_text)}\n}}"
                )
                body_parts.append(rf"\needspace{{{need_pt:.1f}pt}}")
                if sec.get("pin_bottom", True) and not inline_outputs:
                    body_parts.append(r"\par\vspace{4pt plus 1fill}")
                body_parts.append(
                    "\\noindent\\begin{minipage}{\\textwidth}\n"
                    f"{heading_tex}\n{res_body}\n"
                    r"\end{minipage}"
                )
        else:
            # Custom user-defined section (e.g., objective, algorithm, procedure, conclusion, notes)
            sec_blocks = (exp.content_blocks or {}).get(sec_id)
            content = (exp.custom_sections or {}).get(sec_id, "").strip()
            if not sec_blocks and not content:
                continue
            body_parts.append(_render_section_heading_tex(sec, config))
            if sec_blocks:
                body_parts.append(format_blocks_latex(sec_blocks, sec, config, exp_work_dir=exp_work_dir))
            elif "<" in content and ">" in content:
                body_parts.append(format_html_to_latex(content, sec, config))
            else:
                indent_in = float(sec.get("indent_in", 0.5))
                body_parts.append(
                    format_aim_latex(
                        content,
                        indent_in=indent_in,
                        font_pt=float(sec.get("body_pt") or sizes["aim_pt"]),
                        leading_pt=float(sec.get("line_spacing_pt") or sizes["aim_leading_pt"]),
                    )
                )

    if inline_outputs and not outputs_first and (exp.outputs or exp.output_html.strip()):
        if is_manual and manual.get("page_break_before_output"):
            body_parts.append(r"\newpage")
        else:
            body_parts.append(r"\vspace{10pt}")
        body_parts.extend(_build_outputs_inner_chunks(exp.outputs, config, inline=True, output_html=exp.output_html))

    return _render_template(
        tpl,
        {
            "PAPER_DOC_OPT": config.get("paper", "a4paper"),
            "PREAMBLE_COMMON": preamble_common,
            "WRITEUP_BODY": "\n".join(body_parts),
        },
    )


def _build_border_hook(config: dict[str, Any]) -> str:
    border = config["border"]
    if not border.get("enabled", True) or border.get("position") == "none":
        return ""
    inset = float(border["inset_pt"])
    thick = float(border["thickness_pt"])
    color = border.get("color", "black")
    style = border.get("style", "solid")
    style_opt = ""
    if style == "dashed":
        style_opt = ", dashed"
    elif style == "dotted":
        style_opt = ", dotted"

    extra_rect = ""
    if style == "double":
        inner_inset = inset + thick + 2.5
        extra_rect = (
            f"      \\draw[line width={thick}pt, {color}]\n"
            f"        ([xshift={inner_inset}pt, yshift=-{inner_inset}pt]current page.north west)\n"
            "        rectangle\n"
            f"        ([xshift=-{inner_inset}pt, yshift={inner_inset}pt]current page.south east);\n"
        )

    return (
        "\\AddToHook{shipout/background}{%\n"
        "  \\ifdrawborder\n"
        "    \\begin{tikzpicture}[remember picture, overlay]\n"
        f"      \\draw[line width={thick}pt, {color}{style_opt}]\n"
        f"        ([xshift={inset}pt, yshift=-{inset}pt]current page.north west)\n"
        "        rectangle\n"
        f"        ([xshift=-{inset}pt, yshift={inset}pt]current page.south east);\n"
        f"{extra_rect}"
        "    \\end{tikzpicture}%\n"
        "  \\fi\n"
        "}"
    )


def _should_draw_border(page_type: str, config: dict[str, Any]) -> int:
    border = config.get("border", {})
    if not border.get("enabled", True):
        return 0
    pos = border.get("position", "all")
    if pos == "none":
        return 0
    if pos == "writeup_only":
        return 1 if page_type == "program" else 0
    if pos == "output_only":
        return 1 if page_type == "output" else 0
    return 1


def _parse_page_set(spec: str) -> set[int]:
    """Parse a page range string like '1-2, 5, 8-10' into a set of 1-based integers."""
    result: set[int] = set()
    if not spec or not str(spec).strip():
        return result
    for part in str(spec).split(","):
        p = part.strip()
        if not p:
            continue
        if "-" in p:
            bounds = p.split("-", 1)
            try:
                lo, hi = int(bounds[0].strip()), int(bounds[1].strip())
                if lo <= hi:
                    result.update(range(lo, min(hi + 1, lo + 500)))
            except ValueError:
                continue
        else:
            try:
                result.add(int(p))
            except ValueError:
                continue
    return result


def _page_number_flags(page_type: str, config: dict[str, Any], physical_page: int = 1) -> tuple[int, int]:
    """Return (show_number, step_counter) as 1 or 0 for the given page_type and physical_page."""
    pn = config.get("page_numbering", {})
    mode = pn.get("mode", "writeup_only")
    include_cycle = bool(pn.get("include_cycle_in_count", False))
    count_hidden = bool(pn.get("count_hidden_pages", False))
    hide_on_cycle = bool(pn.get("hide_on_cycle", True))
    start_phys = max(1, int(pn.get("start_from_physical_page", 1) or 1))
    skip_pages = _parse_page_set(pn.get("custom_skip_pages", ""))

    if mode == "none":
        return 0, 0
    if physical_page < start_phys or physical_page in skip_pages:
        return 0, 0

    def _ret(show: int, step_default: int) -> tuple[int, int]:
        step = 1 if (show or step_default or count_hidden) else 0
        return show, step

    if mode == "all":
        if page_type == "cycle":
            if not include_cycle:
                return _ret(0, 0)
            return _ret(0 if hide_on_cycle else 1, 1)
        return 1, 1
    if mode == "writeup_only":
        return _ret(1 if page_type == "program" else 0, 1 if page_type == "program" else 0)
    if mode == "output_only":
        return _ret(1 if page_type == "output" else 0, 1 if page_type == "output" else 0)
    if mode == "program_and_output":
        s = 1 if page_type in ("program", "output") else 0
        return _ret(s, s)
    if mode == "program_and_cycle":
        s = 1 if page_type in ("program", "cycle") else 0
        return _ret(s, s)
    if mode == "program_output_no_cycle":
        if page_type == "cycle":
            return _ret(0, 1 if include_cycle else 0)
        s = 1 if page_type in ("program", "output") else 0
        return _ret(s, s)
    if mode == "cycle_only":
        return _ret(1 if page_type == "cycle" else 0, 1 if page_type == "cycle" else 0)
    if mode == "custom":
        cp = pn.get("custom_pages", {})
        show = 1 if cp.get(page_type, False) else 0
        if page_type == "cycle" and hide_on_cycle:
            show = 0
        return _ret(show, 1 if (show or (page_type == "cycle" and include_cycle)) else 0)
    return _ret(1 if page_type == "program" else 0, 1 if page_type == "program" else 0)


def _build_cycle_cover_tex(cycle_num: int, config: dict[str, Any]) -> str:
    headings = config.get("headings", {})
    cl = config.get("cycle_layout", {})
    sizes = config["sizes"]
    label = headings.get("cycle_label", "CYCLE")
    if cl.get("divider_uppercase", True):
        label = label.upper()
    text = escape_latex_text(f"{label}  {cycle_num}")
    subtitle = escape_latex_text(cl.get("divider_subtitle", "").strip())
    style = cl.get("divider_style", "centered_bold")
    title_pt = sizes.get("cycle_title_pt", 36)
    lead_pt = float(title_pt) + 6

    sub_tex = rf"\\[10pt]{{\fontsize{{14}}{{18}}\selectfont\mdseries {subtitle}}}" if subtitle else ""
    if style == "boxed":
        return (
            r"\begin{tikzpicture}[remember picture, overlay]"
            rf"\node[anchor=center, draw, line width=1pt, inner sep=18pt, align=center, font=\headingfont\fontsize{{{title_pt}}}{{{lead_pt}}}\selectfont\bfseries] at (current page.center) {{{text}{sub_tex}}};"
            r"\end{tikzpicture}"
        )
    if style == "minimal_top":
        return (
            r"\vspace*{25mm}"
            rf"\begin{{center}}\headingfont\fontsize{{{title_pt}}}{{{lead_pt}}}\selectfont\bfseries {text}{sub_tex}\end{{center}}"
        )
    return (
        r"\begin{tikzpicture}[remember picture, overlay]"
        rf"\node[anchor=center, align=center, font=\headingfont\fontsize{{{title_pt}}}{{{lead_pt}}}\selectfont\bfseries] at (current page.center) {{{text}{sub_tex}}};"
        r"\end{tikzpicture}"
    )


def _format_num_preview(n: int, style: str, prefix: str, suffix: str) -> str:
    if style == "roman":
        vals = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
        res, v = [], n
        for k, sym in vals:
            while v >= k:
                res.append(sym)
                v -= k
        s = "".join(res)
    elif style == "roman_lower":
        s = _format_num_preview(n, "roman", "", "").lower()
    elif style == "arabic_pad":
        s = str(n).zfill(2)
    else:
        s = str(n)
    return f"{prefix}{s}{suffix}"


def preview_page_plan(experiments: list[Experiment], config: dict[str, Any]) -> list[dict[str, Any]]:
    """Return a fast structural preview of pages and page numbers without running XeLaTeX."""
    pn = config.get("page_numbering", {})
    cl = config.get("cycle_layout", {})
    arr = config.get("arrangement", {})
    include_cycles = bool(cl.get("include_cycle_pages", config["layout"].get("include_cycle_pages", True)))
    arrangement = arr.get("page_arrangement", "two_sided_spread")
    start_num = int(pn.get("start_number", 1) or 1)
    counter = start_num - 1
    current_cycle: int | None = None
    cycle_seq = 0
    plan: list[dict[str, Any]] = []
    phys_page = 1

    def add_page(ptype: str, label: str) -> None:
        nonlocal counter, phys_page
        show, step = _page_number_flags(ptype, config, physical_page=phys_page)
        if step:
            counter += 1
        disp = _format_num_preview(counter, pn.get("style", "arabic"), pn.get("prefix", ""), pn.get("suffix", "")) if show else "— (hidden)"
        plan.append({
            "physical_page": phys_page,
            "type": ptype,
            "label": label,
            "displayed_number": disp,
            "numbered": bool(show),
        })
        phys_page += 1

    for seq_idx, exp in enumerate(experiments, start=1):
        if exp.cycle != current_cycle:
            cycle_seq = 1
            if pn.get("scope") == "per_cycle":
                counter = start_num - 1
            if include_cycles:
                if arrangement == "two_sided_spread" and phys_page % 2 == 0:
                    add_page("blank", "Alignment Blank Page")
                add_page("cycle", f"{config['headings'].get('cycle_label', 'CYCLE')} {exp.cycle} Divider")
            current_cycle = exp.cycle
        else:
            cycle_seq += 1

        exp_num = format_experiment_number(exp, seq_idx, cycle_seq, config)
        if arrangement == "two_sided_spread":
            if phys_page % 2 == 1:
                add_page("blank", "Spread Alignment Blank Page")
            add_page("output" if exp.outputs else "blank", f"Exp {exp_num}: Output")
            add_page("program", f"Exp {exp_num}: {exp.title}")
        elif arrangement == "separate_pages":
            add_page("program", f"Exp {exp_num}: {exp.title}")
            if exp.outputs:
                add_page("output", f"Exp {exp_num}: Output")
        elif arrangement == "output_then_program":
            if exp.outputs:
                add_page("output", f"Exp {exp_num}: Output")
            add_page("program", f"Exp {exp_num}: {exp.title}")
        else:
            add_page("program", f"Exp {exp_num}: {exp.title}" + (" + Output" if exp.outputs else ""))
    return plan


def generate_record_pdf(
    experiments: list[Experiment],
    output_pdf_path: str | Path,
    config: dict[str, Any] | None = None,
    templates_dir: str | Path | None = None,
    keep_build_dir: str | Path | None = None,
) -> Path:
    """Compile all experiments into a single practical record PDF using the user's configuration."""
    if not experiments:
        raise ValueError("At least one experiment is required to generate a PDF.")

    cfg = config or load_config()
    tpl_dir = Path(templates_dir) if templates_dir else Path(__file__).resolve().parent.parent / "templates"
    out_pdf = Path(output_pdf_path).resolve()
    out_pdf.parent.mkdir(parents=True, exist_ok=True)

    engine = cfg["latex"]["engine"]
    extra_args = cfg["latex"]["extra_args"]
    preamble_common = _build_preamble_common(tpl_dir, cfg)

    tmp_ctx = None
    if keep_build_dir:
        work_dir = Path(keep_build_dir).resolve()
        work_dir.mkdir(parents=True, exist_ok=True)
    else:
        tmp_ctx = tempfile.TemporaryDirectory(prefix="record_build_")
        work_dir = Path(tmp_ctx.name)

    try:
        body_commands: list[str] = []
        pdf_page_cursor = 1
        current_cycle: int | None = None
        cycle_seq_idx = 0

        cl = cfg.get("cycle_layout", {})
        arr = cfg.get("arrangement", {})
        pn = cfg.get("page_numbering", {})
        include_cycles = bool(cl.get("include_cycle_pages", cfg["layout"].get("include_cycle_pages", True)))
        default_arrangement = arr.get("page_arrangement", "two_sided_spread")
        is_manual_mode = arr.get("layout_mode", "automatic") == "manual"
        avoid_blanks = bool(arr.get("avoid_blank_pages", False)) and not is_manual_mode
        start_num = int(pn.get("start_number", 1) or 1)

        for idx, exp in enumerate(experiments, start=1):
            exp_dir = work_dir / f"exp_{idx:03d}"
            exp_dir.mkdir(parents=True, exist_ok=True)

            if exp.cycle != current_cycle:
                cycle_seq_idx = 1
                if pn.get("scope") == "per_cycle" and current_cycle is not None:
                    body_commands.append(rf"\setcounter{{recordpage}}{{{start_num - 1}}}")
                if include_cycles:
                    if default_arrangement == "two_sided_spread" and not avoid_blanks and pdf_page_cursor % 2 == 0:
                        sn, sc = _page_number_flags("blank", cfg, pdf_page_cursor)
                        db = _should_draw_border("blank", cfg)
                        body_commands.append(rf"\BlankBorderPage{{{sn}}}{{{sc}}}{{{db}}}")
                        pdf_page_cursor += 1
                    sn, sc = _page_number_flags("cycle", cfg, pdf_page_cursor)
                    db = _should_draw_border("cycle", cfg)
                    cover_tex = _build_cycle_cover_tex(exp.cycle, cfg)
                    body_commands.append(rf"\CycleCoverPage{{{cover_tex}}}{{{sn}}}{{{sc}}}{{{db}}}")
                    pdf_page_cursor += 1
                current_cycle = exp.cycle
            else:
                cycle_seq_idx += 1

            manual = exp.manual_layout or {}
            if is_manual_mode and manual.get("insert_blank_page_before"):
                sn, sc = _page_number_flags("blank", cfg, pdf_page_cursor)
                db = _should_draw_border("blank", cfg)
                body_commands.append(rf"\BlankBorderPage{{{sn}}}{{{sc}}}{{{db}}}")
                pdf_page_cursor += 1

            exp_arr = (manual.get("arrangement_override") if is_manual_mode else None) or default_arrangement
            inline_mode = exp_arr in ("program_then_output", "output_then_program", "same_page_if_fits", "auto_space")
            outputs_first = exp_arr == "output_then_program"

            if exp_arr == "two_sided_spread":
                if pdf_page_cursor % 2 == 1 and not avoid_blanks:
                    sn, sc = _page_number_flags("blank", cfg, pdf_page_cursor)
                    db = _should_draw_border("blank", cfg)
                    body_commands.append(rf"\BlankBorderPage{{{sn}}}{{{sc}}}{{{db}}}")
                    pdf_page_cursor += 1

                out_pages_count = 0
                out_pdf_part: Path | None = None
                if exp.outputs or (exp.output_html and exp.output_html.strip()):
                    out_tex = exp_dir / "outputs.tex"
                    out_tex.write_text(_build_outputs_tex(exp, tpl_dir, preamble_common, cfg), encoding="utf-8")
                    out_pdf_part = compile_tex(out_tex, exp_dir, engine=engine, extra_args=extra_args, passes=1)
                    with fitz.open(out_pdf_part) as d:
                        out_pages_count = len(d)

                writeup_tex = exp_dir / "writeup.tex"
                writeup_tex.write_text(
                    _build_writeup_tex(exp, idx, cycle_seq_idx, exp_dir, tpl_dir, preamble_common, cfg, inline_outputs=False),
                    encoding="utf-8",
                )
                writeup_pdf_part = compile_tex(writeup_tex, exp_dir, engine=engine, extra_args=extra_args, passes=1)
                with fitz.open(writeup_pdf_part) as d:
                    writeup_pages_count = len(d)

                spread_count = max(out_pages_count, writeup_pages_count, 1)
                for p_idx in range(1, spread_count + 1):
                    if p_idx <= out_pages_count and out_pdf_part is not None:
                        sn, sc = _page_number_flags("output", cfg, pdf_page_cursor)
                        db = _should_draw_border("output", cfg)
                        body_commands.append(rf"\IncludeRecordPage{{{_tex_path_str(out_pdf_part)}}}{{{p_idx}}}{{{sn}}}{{{sc}}}{{{db}}}")
                        pdf_page_cursor += 1
                    elif not avoid_blanks:
                        sn, sc = _page_number_flags("blank", cfg, pdf_page_cursor)
                        db = _should_draw_border("blank", cfg)
                        body_commands.append(rf"\BlankBorderPage{{{sn}}}{{{sc}}}{{{db}}}")
                        pdf_page_cursor += 1

                    if p_idx <= writeup_pages_count:
                        sn, sc = _page_number_flags("program", cfg, pdf_page_cursor)
                        db = _should_draw_border("program", cfg)
                        body_commands.append(rf"\IncludeRecordPage{{{_tex_path_str(writeup_pdf_part)}}}{{{p_idx}}}{{{sn}}}{{{sc}}}{{{db}}}")
                        pdf_page_cursor += 1
                    elif not avoid_blanks:
                        sn, sc = _page_number_flags("blank", cfg, pdf_page_cursor)
                        db = _should_draw_border("blank", cfg)
                        body_commands.append(rf"\BlankBorderPage{{{sn}}}{{{sc}}}{{{db}}}")
                        pdf_page_cursor += 1
            elif exp_arr == "separate_pages":
                writeup_tex = exp_dir / "writeup.tex"
                writeup_tex.write_text(
                    _build_writeup_tex(exp, idx, cycle_seq_idx, exp_dir, tpl_dir, preamble_common, cfg, inline_outputs=False),
                    encoding="utf-8",
                )
                writeup_pdf_part = compile_tex(writeup_tex, exp_dir, engine=engine, extra_args=extra_args, passes=1)
                with fitz.open(writeup_pdf_part) as d:
                    for p_idx in range(1, len(d) + 1):
                        sn, sc = _page_number_flags("program", cfg, pdf_page_cursor)
                        db = _should_draw_border("program", cfg)
                        body_commands.append(rf"\IncludeRecordPage{{{_tex_path_str(writeup_pdf_part)}}}{{{p_idx}}}{{{sn}}}{{{sc}}}{{{db}}}")
                        pdf_page_cursor += 1

                if exp.outputs or (exp.output_html and exp.output_html.strip()):
                    out_tex = exp_dir / "outputs.tex"
                    out_tex.write_text(_build_outputs_tex(exp, tpl_dir, preamble_common, cfg), encoding="utf-8")
                    out_pdf_part = compile_tex(out_tex, exp_dir, engine=engine, extra_args=extra_args, passes=1)
                    with fitz.open(out_pdf_part) as d:
                        for p_idx in range(1, len(d) + 1):
                            sn, sc = _page_number_flags("output", cfg, pdf_page_cursor)
                            db = _should_draw_border("output", cfg)
                            body_commands.append(rf"\IncludeRecordPage{{{_tex_path_str(out_pdf_part)}}}{{{p_idx}}}{{{sn}}}{{{sc}}}{{{db}}}")
                            pdf_page_cursor += 1
            else:
                # Inline modes: program_then_output, output_then_program, same_page_if_fits, auto_space, custom
                writeup_tex = exp_dir / "writeup.tex"
                writeup_tex.write_text(
                    _build_writeup_tex(
                        exp, idx, cycle_seq_idx, exp_dir, tpl_dir, preamble_common, cfg,
                        inline_outputs=inline_mode, outputs_first=outputs_first,
                    ),
                    encoding="utf-8",
                )
                writeup_pdf_part = compile_tex(writeup_tex, exp_dir, engine=engine, extra_args=extra_args, passes=1)
                with fitz.open(writeup_pdf_part) as d:
                    for p_idx in range(1, len(d) + 1):
                        sn, sc = _page_number_flags("program", cfg, pdf_page_cursor)
                        db = _should_draw_border("program", cfg)
                        body_commands.append(rf"\IncludeRecordPage{{{_tex_path_str(writeup_pdf_part)}}}{{{p_idx}}}{{{sn}}}{{{sc}}}{{{db}}}")
                        pdf_page_cursor += 1

            if is_manual_mode and manual.get("insert_blank_page_after"):
                sn, sc = _page_number_flags("blank", cfg, pdf_page_cursor)
                db = _should_draw_border("blank", cfg)
                body_commands.append(rf"\BlankBorderPage{{{sn}}}{{{sc}}}{{{db}}}")
                pdf_page_cursor += 1

        # Page number style & header/footer setup
        pn_style = pn.get("style", "arabic")
        if pn_style == "roman":
            num_macro = r"\Roman{recordpage}"
        elif pn_style == "roman_lower":
            num_macro = r"\roman{recordpage}"
        elif pn_style == "arabic_pad":
            num_macro = r"\ifnum\value{recordpage}<10 0\fi\arabic{recordpage}"
        else:
            num_macro = r"\arabic{recordpage}"
        pn_prefix = escape_latex_text(pn.get("prefix", ""))
        pn_suffix = escape_latex_text(pn.get("suffix", ""))
        pn_font = pn.get("font") or cfg["fonts"].get("footer", "Calibri")
        pn_size = pn.get("size_pt", cfg["sizes"].get("page_num_pt", 8))
        pn_weight = r"\bfseries" if pn.get("weight") == "bold" else ""
        pn_color_def = _hex_to_xcolor("pnumcolor", pn.get("color", "#000000"))
        pn_color_cmd = r"\color{pnumcolor}" if pn_color_def else ""
        pn_display = rf"{{\fontspec{{{pn_font}}}\fontsize{{{pn_size}}}{{10}}\selectfont{pn_weight}{pn_color_cmd} {pn_prefix}{num_macro}{pn_suffix}}}"

        pos_v = pn.get("position_v", "bottom")
        pos_h = {"left": "L", "center": "C", "right": "R"}.get(pn.get("position_h", "center"), "C")
        hf_cmd = r"\fancyhead" if pos_v == "top" else r"\fancyfoot"
        hf_lines = [rf"{hf_cmd}[{pos_h}]{{{pn_display}}}"]
        pd = cfg.get("page_design", {})
        if pd.get("header_text"):
            hdr_pos = "L" if (pos_v == "top" and pos_h == "C") else "C"
            hf_lines.append(rf"\fancyhead[{hdr_pos}]{{{{\sffamily\fontsize{{9}}{{11}}\selectfont {escape_latex_text(pd['header_text'])}}}}}")
        if pd.get("footer_text"):
            ftr_pos = "L" if (pos_v == "bottom" and pos_h == "C") else "C"
            hf_lines.append(rf"\fancyfoot[{ftr_pos}]{{{{\sffamily\fontsize{{9}}{{11}}\selectfont {escape_latex_text(pd['footer_text'])}}}}}")

        bg_hook = ""
        if pd.get("background_color") and _hex_to_xcolor("pagebg", pd["background_color"]):
            bg_hook = r"\pagecolor{pagebg}"

        color_defs_master = _build_color_defs(cfg)
        if pn_color_def:
            color_defs_master = (color_defs_master + "\n" + pn_color_def).strip()
        footskip = pn.get("edge_distance_pt", cfg["margins"]["footskip_pt"])

        master_tpl = (tpl_dir / "master_book.tex.tpl").read_text(encoding="utf-8")
        master_tex_content = _render_template(
            master_tpl,
            {
                "PAPER_DOC_OPT": cfg.get("paper", "a4paper"),
                "PAPER_GEOMETRY": _paper_geometry_opt(cfg),
                "TOP_MM": str(cfg["margins"]["top_mm"]),
                "BOTTOM_MM": str(cfg["margins"]["bottom_mm"]),
                "LEFT_MM": str(cfg["margins"]["left_mm"]),
                "RIGHT_MM": str(cfg["margins"]["right_mm"]),
                "FOOTSKIP_PT": str(footskip),
                "MAIN_FONT": cfg["fonts"]["main"],
                "HEADING_FONT": cfg["fonts"].get("heading") or cfg["fonts"]["main"],
                "FOOTER_FONT": pn_font,
                "COLOR_DEFS": color_defs_master,
                "PAGE_BG_HOOK": bg_hook,
                "BORDER_HOOK": _build_border_hook(cfg),
                "START_PAGE_MINUS_ONE": str(start_num - 1),
                "PAGE_NUM_FORMAT_DEF": "",
                "HEADER_FOOTER_SETUP": "\n".join(hf_lines),
                "BODY_PAGES": "\n".join(body_commands),
            },
        )
        master_tex = work_dir / "master_book.tex"
        master_tex.write_text(master_tex_content, encoding="utf-8")
        compiled_pdf = compile_tex(master_tex, work_dir, engine=engine, extra_args=extra_args, passes=2)
        shutil.copy2(compiled_pdf, out_pdf)
        return out_pdf
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()
