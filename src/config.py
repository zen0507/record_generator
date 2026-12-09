"""Configuration loader and full customizable settings schema for the Practical Record Generator."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any


def default_sections() -> list[dict[str, Any]]:
    """Return the default ordered list of document sections."""
    return [
        {
            "id": "aim",
            "label": "AIM:",
            "enabled": True,
            "capitalization": "upper",
            "font": "",
            "size_pt": 14,
            "weight": "bold",
            "alignment": "left",
            "space_before_pt": 0,
            "space_after_pt": 2,
            "pin_bottom": False,
            "indent_in": 0.5,
            "is_custom": False,
        },
        {
            "id": "program",
            "label": "SOURCE CODE:",
            "enabled": True,
            "capitalization": "upper",
            "font": "",
            "size_pt": 14,
            "weight": "bold",
            "alignment": "left",
            "space_before_pt": 8,
            "space_after_pt": 2,
            "pin_bottom": False,
            "indent_in": 0.0,
            "is_custom": False,
        },
        {
            "id": "result",
            "label": "RESULT:",
            "enabled": True,
            "capitalization": "upper",
            "font": "",
            "size_pt": 14,
            "weight": "bold",
            "alignment": "left",
            "space_before_pt": 10,
            "space_after_pt": 2,
            "pin_bottom": True,
            "indent_in": 0.5,
            "is_custom": False,
        },
    ]


DEFAULT_CONFIG: dict[str, Any] = {
    "paper": "a4paper",
    "orientation": "portrait",
    "margins": {
        "top_mm": 10.5,
        "bottom_mm": 20.0,
        "left_mm": 20.0,
        "right_mm": 20.0,
        "footskip_pt": 21.0,
    },
    "border": {
        "enabled": True,
        "style": "solid",  # solid | dashed | dotted | double
        "position": "all",  # all | writeup_only | output_only
        "inset_pt": 24.0,
        "thickness_pt": 0.5,
        "color": "black",
    },
    "fonts": {
        "main": "Times New Roman",
        "footer": "Calibri",
        "code": "",
        "heading": "",
    },
    "sizes": {
        "cycle_title_pt": 36,
        "exp_title_pt": 16,
        "section_heading_pt": 14,
        "sub_heading_pt": 12,
        "meta_pt": 12,
        "aim_pt": 12,
        "aim_leading_pt": 16,
        "code_pt": 12,
        "code_leading_pt": 16,
        "result_pt": 12,
        "result_leading_pt": 16,
        "page_num_pt": 8,
    },
    "layout": {
        "aim_indent_in": 0.5,
        "result_indent_in": 0.5,
        "tab_size": 4,
        "uppercase_title": True,
        "include_cycle_pages": True,
        "output_top_space_mm": 20.0,
        "output_cont_top_space_mm": 8.0,
        "output_max_single_height_mm": 225.0,
        "output_max_page_height_mm": 240.0,
        "output_image_gap_mm": 8.0,
    },
    "page_design": {
        "paragraph_spacing_pt": 0,
        "title_alignment": "center",  # left | center | right
        "heading_alignment": "left",  # left | center | right
        "code_show_line_numbers": False,
        "code_frame": "none",  # none | single | leftline
        "code_bg_color": "",
        "image_alignment": "center",  # left | center | right
        "image_max_width_pct": 100,
        "background_color": "",
        "header_text": "",
        "footer_text": "",
    },
    "headings": {
        "cycle_label": "CYCLE",
        "cycle_meta_label": "Lab Cycle",
        "date_label": "Date",
        "output_heading": "OUTPUT:",
        "output_heading_capitalization": "upper",
        "output_heading_alignment": "left",
        "sections": default_sections(),
    },
    "numbering": {
        "label": "Experiment",  # Experiment | Program No. | Experiment No. | Practical No. | Custom
        "mode": "manual",  # auto | manual
        "scope": "continuous",  # continuous | per_cycle
        "include_cycle_in_number": False,
        "cycle_separator": ".",
        "prefix": "",
        "zero_pad": 0,  # 0, 2, 3
        "show_meta_line": True,
        "show_cycle_on_meta": True,
        "title_with_number": False,
    },
    "page_numbering": {
        "mode": "writeup_only",  # writeup_only | all | output_only | program_and_output | cycle_only | program_output_no_cycle | custom | none
        "custom_pages": {
            "program": True,
            "output": False,
            "cycle": False,
            "blank": False,
        },
        "custom_skip_pages": "",  # e.g. "1-2" or "1, 2, 5"
        "start_from_physical_page": 1,
        "include_cycle_in_count": False,
        "count_hidden_pages": False,
        "hide_on_cycle": True,
        "scope": "continuous",  # continuous | per_cycle
        "style": "arabic",  # arabic | arabic_pad | roman | roman_lower
        "prefix": "",
        "suffix": "",
        "position_v": "bottom",  # bottom | top
        "position_h": "center",  # left | center | right
        "font": "Calibri",
        "size_pt": 8,
        "weight": "normal",  # normal | bold
        "color": "#000000",
        "edge_distance_pt": 21.0,
        "start_number": 1,
    },
    "cycle_layout": {
        "include_cycle_pages": True,
        "separate_page_per_cycle": True,
        "show_cycle_on_every_page": True,
        "restart_program_numbering": False,
        "divider_style": "centered_bold",  # centered_bold | boxed | minimal_top | subtitle
        "divider_uppercase": True,
        "divider_subtitle": "",
    },
    "arrangement": {
        "layout_mode": "automatic",  # automatic | manual
        "page_arrangement": "two_sided_spread",  # two_sided_spread | separate_pages | program_then_output | output_then_program | same_page_if_fits | auto_space | custom
        "output_placement": "auto_pack",  # auto_pack | new_page | same_page | one_per_page | multiple_per_page | auto_resize
        "avoid_blank_pages": False,
    },
    "defaults": {
        "result_text": "The program has been executed successfully and output is verified.",
    },
    "latex": {
        "engine": "xelatex",
        "extra_args": ["--disable-installer", "-interaction=nonstopmode"],
    },
}


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(base)
    for key, val in override.items():
        if isinstance(val, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], val)
        else:
            merged[key] = copy.deepcopy(val)
    return merged


def _sync_legacy_fields(cfg: dict[str, Any]) -> dict[str, Any]:
    """Keep legacy flat keys and new structured keys synchronized."""
    # Sync cycle page inclusion
    if "cycle_layout" in cfg and "include_cycle_pages" in cfg["cycle_layout"]:
        cfg["layout"]["include_cycle_pages"] = bool(cfg["cycle_layout"]["include_cycle_pages"])
    # Sync page_num_pt
    if "page_numbering" in cfg and "size_pt" in cfg["page_numbering"]:
        cfg["sizes"]["page_num_pt"] = cfg["page_numbering"]["size_pt"]
    if "page_numbering" in cfg and "font" in cfg["page_numbering"] and cfg["page_numbering"]["font"]:
        cfg["fonts"]["footer"] = cfg["page_numbering"]["font"]
    if "page_numbering" in cfg and "edge_distance_pt" in cfg["page_numbering"]:
        cfg["margins"]["footskip_pt"] = cfg["page_numbering"]["edge_distance_pt"]
    return cfg


def load_config(config_path: str | Path | None = None) -> dict[str, Any]:
    """Load configuration from JSON, falling back to DEFAULT_CONFIG."""
    if config_path is None:
        candidate = Path(__file__).resolve().parent.parent / "record_config.json"
        config_path = candidate if candidate.exists() else None
    if config_path is None:
        return _sync_legacy_fields(copy.deepcopy(DEFAULT_CONFIG))
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return _sync_legacy_fields(_deep_merge(DEFAULT_CONFIG, data))


def save_config(config: dict[str, Any], config_path: str | Path | None = None) -> dict[str, Any]:
    """Merge with DEFAULT_CONFIG, sync legacy keys, and persist to JSON."""
    target = Path(config_path) if config_path else (Path(__file__).resolve().parent.parent / "record_config.json")
    merged = _sync_legacy_fields(_deep_merge(DEFAULT_CONFIG, config))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")
    return merged
