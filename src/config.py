"""Configuration loader for the Practical Record Generator."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

DEFAULT_CONFIG: dict[str, Any] = {
    "paper": "a4paper",
    "margins": {
        "top_mm": 10.5,
        "bottom_mm": 20.0,
        "left_mm": 20.0,
        "right_mm": 20.0,
        "footskip_pt": 21.0,
    },
    "border": {
        "enabled": True,
        "inset_pt": 24.0,
        "thickness_pt": 0.5,
        "color": "black",
    },
    "fonts": {
        "main": "Times New Roman",
        "footer": "Calibri",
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


def load_config(config_path: str | Path | None = None) -> dict[str, Any]:
    """Load configuration from JSON, falling back to DEFAULT_CONFIG."""
    if config_path is None:
        candidate = Path(__file__).resolve().parent.parent / "record_config.json"
        config_path = candidate if candidate.exists() else None
    if config_path is None:
        return copy.deepcopy(DEFAULT_CONFIG)
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return _deep_merge(DEFAULT_CONFIG, data)
