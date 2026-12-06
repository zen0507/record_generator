"""Built-in and user-defined presets and heading templates."""

from __future__ import annotations

import copy
import json
import uuid
from pathlib import Path
from typing import Any

from .config import DEFAULT_CONFIG, _deep_merge, _sync_legacy_fields, default_sections


def _make_preset(
    preset_id: str,
    name: str,
    description: str,
    overrides: dict[str, Any],
    builtin: bool = True,
) -> dict[str, Any]:
    cfg = _sync_legacy_fields(_deep_merge(DEFAULT_CONFIG, overrides))
    return {
        "id": preset_id,
        "name": name,
        "description": description,
        "builtin": builtin,
        "config": cfg,
    }


def get_builtin_presets() -> list[dict[str, Any]]:
    """Return the 5 ready-made read-only presets."""
    original = _make_preset(
        "original",
        "Original Uploaded Document Style",
        "Exact two-sided spread layout matching web_fair_record.docx (Output left unnumbered, Write-up right numbered, Cycle covers).",
        {},
    )

    traditional_sections = default_sections()
    traditional_sections[1]["label"] = "PROGRAM:"
    traditional = _make_preset(
        "traditional",
        "Traditional College Practical Record",
        "Continuous numbering across cycles, Experiment No. 01 format, PROGRAM heading, page numbers on both program and output pages.",
        {
            "headings": {
                "cycle_label": "PART",
                "cycle_meta_label": "Cycle",
                "output_heading": "OUTPUT:",
                "sections": traditional_sections,
            },
            "numbering": {
                "label": "Experiment No.",
                "mode": "auto",
                "scope": "continuous",
                "zero_pad": 2,
                "show_meta_line": True,
                "show_cycle_on_meta": True,
            },
            "page_numbering": {
                "mode": "program_and_output",
                "include_cycle_in_count": False,
                "style": "arabic",
                "position_v": "bottom",
                "position_h": "right",
                "size_pt": 9,
            },
            "arrangement": {
                "layout_mode": "automatic",
                "page_arrangement": "separate_pages",
                "output_placement": "auto_pack",
                "avoid_blank_pages": True,
            },
        },
    )

    minimal_sections = default_sections()
    minimal_sections[0]["label"] = "Aim"
    minimal_sections[0]["capitalization"] = "title"
    minimal_sections[0]["indent_in"] = 0.0
    minimal_sections[1]["label"] = "Code"
    minimal_sections[1]["capitalization"] = "title"
    minimal_sections[2]["label"] = "Result"
    minimal_sections[2]["capitalization"] = "title"
    minimal_sections[2]["pin_bottom"] = False
    minimal_sections[2]["indent_in"] = 0.0
    minimal = _make_preset(
        "minimal",
        "Minimal Practical Record",
        "Borderless clean layout without cycle divider pages, compact margins, and program followed immediately by output.",
        {
            "border": {"enabled": False},
            "margins": {"top_mm": 15.0, "bottom_mm": 18.0, "left_mm": 18.0, "right_mm": 18.0},
            "fonts": {"main": "Calibri", "footer": "Calibri"},
            "headings": {
                "output_heading": "Output",
                "output_heading_capitalization": "title",
                "sections": minimal_sections,
            },
            "numbering": {
                "label": "Practical No.",
                "mode": "auto",
                "scope": "continuous",
                "zero_pad": 2,
                "show_cycle_on_meta": False,
            },
            "cycle_layout": {
                "include_cycle_pages": False,
                "show_cycle_on_every_page": False,
            },
            "page_numbering": {
                "mode": "all",
                "style": "arabic",
                "position_v": "bottom",
                "position_h": "center",
                "size_pt": 9,
            },
            "arrangement": {
                "layout_mode": "automatic",
                "page_arrangement": "program_then_output",
                "output_placement": "auto_pack",
                "avoid_blank_pages": True,
            },
        },
    )

    modern_sections = default_sections()
    modern_sections[0]["label"] = "OBJECTIVE:"
    modern_sections[1]["label"] = "SOURCE CODE:"
    modern_sections[2]["label"] = "CONCLUSION:"
    modern_sections[2]["pin_bottom"] = False
    modern = _make_preset(
        "modern",
        "Modern Practical Record",
        "Shaded code blocks with line numbers, boxed cycle dividers, same-page program & output packing when space permits.",
        {
            "border": {"enabled": True, "style": "solid", "thickness_pt": 0.75, "inset_pt": 20.0, "color": "black"},
            "fonts": {"main": "Georgia", "footer": "Calibri", "code": "Consolas"},
            "page_design": {
                "code_show_line_numbers": True,
                "code_frame": "leftline",
                "code_bg_color": "#F8FAFC",
                "title_alignment": "left",
            },
            "headings": {
                "cycle_label": "MODULE",
                "cycle_meta_label": "Module",
                "output_heading": "OUTPUT:",
                "sections": modern_sections,
            },
            "numbering": {
                "label": "Program No.",
                "mode": "auto",
                "scope": "per_cycle",
                "include_cycle_in_number": True,
                "cycle_separator": ".",
                "zero_pad": 2,
            },
            "cycle_layout": {
                "include_cycle_pages": True,
                "divider_style": "boxed",
                "restart_program_numbering": True,
            },
            "page_numbering": {
                "mode": "all",
                "include_cycle_in_count": True,
                "style": "arabic",
                "prefix": "Page ",
                "position_v": "bottom",
                "position_h": "right",
                "size_pt": 9,
            },
            "arrangement": {
                "layout_mode": "automatic",
                "page_arrangement": "same_page_if_fits",
                "output_placement": "auto_pack",
                "avoid_blank_pages": True,
            },
        },
    )

    blank = _make_preset(
        "blank",
        "Blank Custom Template",
        "Clean starting point with minimal styling so you can build your own practical record format from scratch.",
        {
            "border": {"enabled": False},
            "cycle_layout": {"include_cycle_pages": False},
            "page_numbering": {"mode": "all", "position_v": "bottom", "position_h": "center"},
            "arrangement": {
                "layout_mode": "automatic",
                "page_arrangement": "separate_pages",
                "avoid_blank_pages": True,
            },
        },
    )

    return [original, traditional, minimal, modern, blank]


def _read_user_store(store_path: Path) -> dict[str, Any]:
    if not store_path.exists():
        return {"presets": [], "heading_templates": [], "active_preset_id": "original"}
    try:
        data = json.loads(store_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"presets": [], "heading_templates": [], "active_preset_id": "original"}
        data.setdefault("presets", [])
        data.setdefault("heading_templates", [])
        data.setdefault("active_preset_id", "original")
        return data
    except Exception:
        return {"presets": [], "heading_templates": [], "active_preset_id": "original"}


def _write_user_store(store_path: Path, data: dict[str, Any]) -> None:
    store_path.parent.mkdir(parents=True, exist_ok=True)
    store_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def list_all_presets(store_path: Path) -> dict[str, Any]:
    """Return built-in + user presets, heading templates, and active preset id."""
    store = _read_user_store(store_path)
    builtins = get_builtin_presets()
    user_presets = [
        {
            "id": p["id"],
            "name": p["name"],
            "description": p.get("description", ""),
            "builtin": False,
            "config": _sync_legacy_fields(_deep_merge(DEFAULT_CONFIG, p.get("config", {}))),
        }
        for p in store.get("presets", [])
    ]
    return {
        "presets": builtins + user_presets,
        "heading_templates": store.get("heading_templates", []),
        "active_preset_id": store.get("active_preset_id", "original"),
    }


def get_preset_by_id(preset_id: str, store_path: Path) -> dict[str, Any] | None:
    all_data = list_all_presets(store_path)
    for p in all_data["presets"]:
        if p["id"] == preset_id:
            return p
    return None


def save_user_preset(
    store_path: Path,
    name: str,
    config: dict[str, Any],
    description: str = "",
    preset_id: str | None = None,
) -> dict[str, Any]:
    store = _read_user_store(store_path)
    clean_cfg = _sync_legacy_fields(_deep_merge(DEFAULT_CONFIG, config))
    if preset_id:
        for p in store["presets"]:
            if p["id"] == preset_id:
                p["name"] = name.strip() or p["name"]
                p["description"] = description.strip()
                p["config"] = clean_cfg
                _write_user_store(store_path, store)
                return {**p, "builtin": False}
    new_preset = {
        "id": f"user_{uuid.uuid4().hex[:8]}",
        "name": name.strip() or "Custom Preset",
        "description": description.strip(),
        "builtin": False,
        "config": clean_cfg,
    }
    store["presets"].append(new_preset)
    store["active_preset_id"] = new_preset["id"]
    _write_user_store(store_path, store)
    return new_preset


def delete_user_preset(store_path: Path, preset_id: str) -> bool:
    store = _read_user_store(store_path)
    before = len(store["presets"])
    store["presets"] = [p for p in store["presets"] if p["id"] != preset_id]
    if len(store["presets"]) == before:
        return False
    if store.get("active_preset_id") == preset_id:
        store["active_preset_id"] = "original"
    _write_user_store(store_path, store)
    return True


def set_active_preset_id(store_path: Path, preset_id: str) -> None:
    store = _read_user_store(store_path)
    store["active_preset_id"] = preset_id
    _write_user_store(store_path, store)


def save_heading_template(store_path: Path, name: str, headings_cfg: dict[str, Any]) -> dict[str, Any]:
    store = _read_user_store(store_path)
    tpl = {
        "id": f"htpl_{uuid.uuid4().hex[:8]}",
        "name": name.strip() or "Custom Headings",
        "headings": copy.deepcopy(headings_cfg),
    }
    store.setdefault("heading_templates", []).append(tpl)
    _write_user_store(store_path, store)
    return tpl


def delete_heading_template(store_path: Path, tpl_id: str) -> bool:
    store = _read_user_store(store_path)
    before = len(store.get("heading_templates", []))
    store["heading_templates"] = [t for t in store.get("heading_templates", []) if t["id"] != tpl_id]
    if len(store["heading_templates"]) == before:
        return False
    _write_user_store(store_path, store)
    return True
