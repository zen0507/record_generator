"""Two-pass LaTeX layout engine preserving the original practical record format."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any

import fitz
from PIL import Image

from .compiler import compile_tex
from .config import load_config
from .latex_utils import escape_latex_text, format_aim_latex, prepare_code_file
from .models import Experiment, OutputItem


def _tex_path_str(path: Path) -> str:
    return path.resolve().as_posix()


def _render_template(template_text: str, mapping: dict[str, str]) -> str:
    result = template_text
    for key, val in mapping.items():
        result = result.replace(f"@@{key}@@", val)
    return result


def _build_preamble_common(templates_dir: Path, config: dict[str, Any]) -> str:
    tpl = (templates_dir / "preamble_common.tex").read_text(encoding="utf-8")
    return _render_template(
        tpl,
        {
            "TOP_MM": str(config["margins"]["top_mm"]),
            "BOTTOM_MM": str(config["margins"]["bottom_mm"]),
            "LEFT_MM": str(config["margins"]["left_mm"]),
            "RIGHT_MM": str(config["margins"]["right_mm"]),
            "FOOTSKIP_PT": str(config["margins"]["footskip_pt"]),
            "MAIN_FONT": config["fonts"]["main"],
            "FOOTER_FONT": config["fonts"]["footer"],
            "CODE_PT": str(config["sizes"]["code_pt"]),
            "CODE_LEADING_PT": str(config["sizes"]["code_leading_pt"]),
            "TAB_SIZE": str(config["layout"]["tab_size"]),
        },
    )


def _measure_output_block_mm(
    item: OutputItem,
    content_width_mm: float,
    max_single_h_mm: float,
    scale_factor: float = 1.0,
) -> tuple[float, float, float]:
    """Return (render_width_mm, render_height_mm, caption_extra_mm)."""
    with Image.open(item.path) as img:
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
    """Group output screenshots into pages without distortion or awkward overflow.

    Returns list of ([(OutputItem, max_w_mm, max_h_mm), ...], is_first_page).
    """
    if not outputs:
        return []

    margins = config["margins"]
    layout = config["layout"]
    content_w_mm = 210.0 - float(margins["left_mm"]) - float(margins["right_mm"])
    first_avail_mm = (
        297.0
        - float(margins["top_mm"])
        - float(margins["bottom_mm"])
        - float(layout["output_top_space_mm"])
        - 18.0  # OUTPUT: heading + safety margin
    )
    cont_avail_mm = (
        297.0
        - float(margins["top_mm"])
        - float(margins["bottom_mm"])
        - float(layout["output_cont_top_space_mm"])
        - 10.0  # safety margin
    )
    max_single_h = float(layout["output_max_single_height_mm"])
    gap_mm = float(layout["output_image_gap_mm"])

    pages: list[tuple[list[tuple[OutputItem, float, float]], bool]] = []
    idx = 0
    is_first = True

    while idx < len(outputs):
        avail_mm = first_avail_mm if is_first else cont_avail_mm

        # Try fitting 3, 2, or 1 images cleanly onto this page.
        # Allow a gentle width scale down to 0.78 when 2 or 3 images almost fit on 1 page.
        chosen_group: list[tuple[OutputItem, float, float]] | None = None
        for count in (3, 2):
            if idx + count > len(outputs):
                continue
            subset = outputs[idx : idx + count]
            for scale in (1.0, 0.92, 0.85, 0.78):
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


def _build_outputs_tex(
    exp: Experiment,
    templates_dir: Path,
    preamble_common: str,
    config: dict[str, Any],
) -> str:
    tpl = (templates_dir / "experiment_outputs.tex.tpl").read_text(encoding="utf-8")
    layout = config["layout"]
    sizes = config["sizes"]
    pages = _pack_outputs_into_pages(exp.outputs, config)

    chunks: list[str] = []
    for page_idx, (items, is_first) in enumerate(pages):
        if page_idx > 0:
            chunks.append(r"\newpage")
        top_space = layout["output_top_space_mm"] if is_first else layout["output_cont_top_space_mm"]
        chunks.append(rf"\vspace*{{{top_space}mm}}")
        if is_first:
            chunks.append(
                rf"\noindent{{\fontsize{{{sizes['section_heading_pt']}}}{{18}}\selectfont\bfseries OUTPUT:}}\par\vspace{{6pt}}"
            )

        for item_idx, (item, w_mm, h_mm) in enumerate(items):
            if item_idx > 0:
                chunks.append(rf"\vspace{{{layout['output_image_gap_mm']}mm}}")
            cap = escape_latex_text(item.caption.strip())
            img_path = _tex_path_str(Path(item.path))
            if cap and item.caption_position == "above":
                chunks.append(
                    rf"\noindent{{\fontsize{{{sizes['sub_heading_pt']}}}{{16}}\selectfont\bfseries\underline{{{cap}}}}}\par\vspace{{4pt}}"
                )
            chunks.append(
                rf"{{\centering\includegraphics[width={w_mm:.2f}mm,height={h_mm:.2f}mm,keepaspectratio]{{{img_path}}}\par}}"
            )
            if cap and item.caption_position == "below":
                chunks.append(
                    rf"\vspace{{4pt}}\noindent{{\fontsize{{{sizes['sub_heading_pt']}}}{{16}}\selectfont\bfseries {cap}}}\par"
                )

    return _render_template(
        tpl,
        {
            "PREAMBLE_COMMON": preamble_common,
            "OUTPUT_PAGES_CONTENT": "\n".join(chunks),
        },
    )


def _build_writeup_tex(
    exp: Experiment,
    exp_work_dir: Path,
    templates_dir: Path,
    preamble_common: str,
    config: dict[str, Any],
) -> str:
    tpl = (templates_dir / "experiment_writeup.tex.tpl").read_text(encoding="utf-8")
    sizes = config["sizes"]
    layout = config["layout"]

    title_raw = exp.title.upper() if layout.get("uppercase_title", True) else exp.title
    date_block = rf"\hfill Date: {escape_latex_text(exp.date)}" if exp.date else ""
    aim_latex = format_aim_latex(
        exp.aim,
        indent_in=float(layout["aim_indent_in"]),
        font_pt=float(sizes["aim_pt"]),
        leading_pt=float(sizes["aim_leading_pt"]),
    )

    code_chunks: list[str] = []
    for idx, block in enumerate(exp.program, start=1):
        if block.filename:
            if idx > 1:
                code_chunks.append(r"\vspace{4pt}")
            fname_tex = escape_latex_text(block.filename)
            code_chunks.append(
                rf"\noindent{{\fontsize{{{sizes['sub_heading_pt']}}}{{16}}\selectfont\bfseries\underline{{{fname_tex}}}}}\par\vspace{{2pt}}"
            )
        code_file, esc_open, esc_close = prepare_code_file(
            block.code,
            exp_work_dir / f"code_{idx}.txt",
        )
        code_chunks.append(
            rf"\lstinputlisting[escapeinside={{{esc_open}}}{{{esc_close}}}]{{{_tex_path_str(code_file)}}}"
        )

    result_text = exp.result.strip() or config["defaults"]["result_text"]

    return _render_template(
        tpl,
        {
            "PREAMBLE_COMMON": preamble_common,
            "META_PT": str(sizes["meta_pt"]),
            "CYCLE": str(exp.cycle),
            "DATE_BLOCK": date_block,
            "EXPERIMENT_NUM": str(exp.experiment),
            "EXP_TITLE_PT": str(sizes["exp_title_pt"]),
            "TITLE": escape_latex_text(title_raw),
            "SECTION_HEADING_PT": str(sizes["section_heading_pt"]),
            "AIM_CONTENT": aim_latex,
            "CODE_BLOCKS": "\n".join(code_chunks),
            "RESULT_INDENT_IN": str(layout["result_indent_in"]),
            "RESULT_PT": str(sizes["result_pt"]),
            "RESULT_LEADING_PT": str(sizes["result_leading_pt"]),
            "RESULT_TEXT": escape_latex_text(result_text),
        },
    )


def _build_border_hook(config: dict[str, Any]) -> str:
    border = config["border"]
    if not border.get("enabled", True):
        return ""
    inset = border["inset_pt"]
    thick = border["thickness_pt"]
    color = border["color"]
    return (
        "\\AddToHook{shipout/background}{%\n"
        "  \\begin{tikzpicture}[remember picture, overlay]\n"
        f"    \\draw[line width={thick}pt, {color}]\n"
        f"      ([xshift={inset}pt, yshift=-{inset}pt]current page.north west)\n"
        "      rectangle\n"
        f"      ([xshift=-{inset}pt, yshift={inset}pt]current page.south east);\n"
        "  \\end{tikzpicture}%\n"
        "}"
    )


def generate_record_pdf(
    experiments: list[Experiment],
    output_pdf_path: str | Path,
    config: dict[str, Any] | None = None,
    templates_dir: str | Path | None = None,
    keep_build_dir: str | Path | None = None,
) -> Path:
    """Compile all experiments into a single practical record PDF matching the original layout."""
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
        pdf_page_cursor = 1  # 1-indexed physical PDF page parity (odd=recto, even=verso)
        current_cycle: int | None = None
        include_cycles = bool(cfg["layout"].get("include_cycle_pages", True))

        for idx, exp in enumerate(experiments, start=1):
            exp_dir = work_dir / f"exp_{idx:03d}"
            exp_dir.mkdir(parents=True, exist_ok=True)

            # Cycle title cover page (always placed on an odd/recto page, unnumbered)
            if include_cycles and exp.cycle != current_cycle:
                if pdf_page_cursor % 2 == 0:
                    body_commands.append(r"\BlankBorderPage")
                    pdf_page_cursor += 1
                body_commands.append(rf"\CycleCoverPage{{{exp.cycle}}}")
                pdf_page_cursor += 1
                current_cycle = exp.cycle

            # Ensure the spread starts with an even/verso left-hand output page
            if pdf_page_cursor % 2 == 1:
                body_commands.append(r"\BlankBorderPage")
                pdf_page_cursor += 1

            # Pass 1A: compile outputs PDF (if any screenshots exist)
            out_pages_count = 0
            out_pdf_part: Path | None = None
            if exp.outputs:
                out_tex = exp_dir / "outputs.tex"
                out_tex.write_text(_build_outputs_tex(exp, tpl_dir, preamble_common, cfg), encoding="utf-8")
                out_pdf_part = compile_tex(out_tex, exp_dir, engine=engine, extra_args=extra_args, passes=1)
                with fitz.open(out_pdf_part) as d:
                    out_pages_count = len(d)

            # Pass 1B: compile writeup PDF
            writeup_tex = exp_dir / "writeup.tex"
            writeup_tex.write_text(
                _build_writeup_tex(exp, exp_dir, tpl_dir, preamble_common, cfg),
                encoding="utf-8",
            )
            writeup_pdf_part = compile_tex(writeup_tex, exp_dir, engine=engine, extra_args=extra_args, passes=1)
            with fitz.open(writeup_pdf_part) as d:
                writeup_pages_count = len(d)

            spread_count = max(out_pages_count, writeup_pages_count, 1)
            for p_idx in range(1, spread_count + 1):
                # Left page (even/verso): Output or Blank
                if p_idx <= out_pages_count and out_pdf_part is not None:
                    body_commands.append(rf"\IncludeUnnumberedPage{{{_tex_path_str(out_pdf_part)}}}{{{p_idx}}}")
                else:
                    body_commands.append(r"\BlankBorderPage")
                pdf_page_cursor += 1

                # Right page (odd/recto): Numbered Experiment Write-up or Blank
                if p_idx <= writeup_pages_count:
                    body_commands.append(rf"\IncludeNumberedPage{{{_tex_path_str(writeup_pdf_part)}}}{{{p_idx}}}")
                else:
                    body_commands.append(r"\BlankBorderPage")
                pdf_page_cursor += 1

        # Pass 2: compile master book twice (for TikZ page border coordinates)
        master_tpl = (tpl_dir / "master_book.tex.tpl").read_text(encoding="utf-8")
        master_tex_content = _render_template(
            master_tpl,
            {
                "TOP_MM": str(cfg["margins"]["top_mm"]),
                "BOTTOM_MM": str(cfg["margins"]["bottom_mm"]),
                "LEFT_MM": str(cfg["margins"]["left_mm"]),
                "RIGHT_MM": str(cfg["margins"]["right_mm"]),
                "FOOTSKIP_PT": str(cfg["margins"]["footskip_pt"]),
                "MAIN_FONT": cfg["fonts"]["main"],
                "FOOTER_FONT": cfg["fonts"]["footer"],
                "BORDER_HOOK": _build_border_hook(cfg),
                "CYCLE_TITLE_PT": str(cfg["sizes"]["cycle_title_pt"]),
                "PAGE_NUM_PT": str(cfg["sizes"]["page_num_pt"]),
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
