"""Data models and input loaders for experiments."""

from __future__ import annotations

import importlib.util
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class CodeBlock:
    """Represents one source code listing (optionally named, e.g. main.php)."""

    code: str
    filename: str | None = None


@dataclass
class OutputItem:
    """Represents one output screenshot with optional caption."""

    path: str
    caption: str = ""
    caption_position: str = "above"  # "above" or "below"


@dataclass
class Experiment:
    """Normalized representation of a single practical experiment."""

    cycle: int
    experiment: int
    title: str
    aim: str
    program: list[CodeBlock] = field(default_factory=list)
    outputs: list[OutputItem] = field(default_factory=list)
    date: str = ""
    result: str = ""
    custom_sections: dict[str, str] = field(default_factory=dict)
    content_blocks: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    section_formats: dict[str, str] = field(default_factory=dict)
    aim_style: dict[str, Any] = field(default_factory=dict)
    aim_html: str = ""
    experiment_desc_html: str = ""
    program_notes_html: str = ""
    output_html: str = ""
    manual_layout: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dictionary."""
        prog_data: Any
        if len(self.program) == 1 and not self.program[0].filename:
            prog_data = self.program[0].code
        else:
            prog_data = [
                {"filename": b.filename or "", "code": b.code}
                for b in self.program
            ]
        out_data = [
            {
                "path": o.path,
                "caption": o.caption,
                "caption_position": o.caption_position,
            }
            for o in self.outputs
        ]
        data: dict[str, Any] = {
            "cycle": self.cycle,
            "experiment": self.experiment,
            "title": self.title,
            "date": self.date,
            "aim": self.aim,
            "program": prog_data,
            "outputs": out_data,
            "result": self.result,
        }
        if self.custom_sections:
            data["custom_sections"] = self.custom_sections
        if self.content_blocks:
            data["content_blocks"] = self.content_blocks
        if self.section_formats:
            data["section_formats"] = self.section_formats
        if self.aim_style:
            data["aim_style"] = self.aim_style
        if self.aim_html:
            data["aim_html"] = self.aim_html
        if self.experiment_desc_html:
            data["experiment_desc_html"] = self.experiment_desc_html
        if self.program_notes_html:
            data["program_notes_html"] = self.program_notes_html
        if self.output_html:
            data["output_html"] = self.output_html
        if self.manual_layout:
            data["manual_layout"] = self.manual_layout
        return data


def _resolve_file_or_inline(value: str, base_dir: Path) -> tuple[str, bool]:
    """Return (text_content, was_file_path)."""
    if "\n" not in value and "\r" not in value and len(value) < 300:
        candidate = Path(value)
        if not candidate.is_absolute():
            candidate = base_dir / candidate
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8-sig"), True
    return value, False


def _parse_program(raw_prog: Any, base_dir: Path) -> list[CodeBlock]:
    if raw_prog is None:
        return []
    if isinstance(raw_prog, str):
        code, _ = _resolve_file_or_inline(raw_prog, base_dir)
        return [CodeBlock(code=code, filename=None)]
    if isinstance(raw_prog, dict):
        fname = raw_prog.get("filename") or None
        if "code" in raw_prog and raw_prog["code"] is not None:
            return [CodeBlock(code=str(raw_prog["code"]), filename=fname)]
        if "file" in raw_prog and raw_prog["file"]:
            fpath = Path(raw_prog["file"])
            if not fpath.is_absolute():
                fpath = base_dir / fpath
            return [CodeBlock(code=fpath.read_text(encoding="utf-8-sig"), filename=fname or fpath.name)]
        return []
    if isinstance(raw_prog, list):
        blocks: list[CodeBlock] = []
        for entry in raw_prog:
            if isinstance(entry, str):
                code, was_file = _resolve_file_or_inline(entry, base_dir)
                fname = Path(entry).name if was_file and len(raw_prog) > 1 else None
                blocks.append(CodeBlock(code=code, filename=fname))
            elif isinstance(entry, dict):
                fname = entry.get("filename") or None
                if "code" in entry and entry["code"] is not None:
                    blocks.append(CodeBlock(code=str(entry["code"]), filename=fname))
                elif "file" in entry and entry["file"]:
                    fpath = Path(entry["file"])
                    if not fpath.is_absolute():
                        fpath = base_dir / fpath
                    blocks.append(
                        CodeBlock(
                            code=fpath.read_text(encoding="utf-8-sig"),
                            filename=fname or fpath.name,
                        )
                    )
        return blocks
    raise TypeError(f"Unsupported 'program' type: {type(raw_prog).__name__}")


def _parse_outputs(raw_outputs: Any, base_dir: Path) -> list[OutputItem]:
    if not raw_outputs:
        return []
    items: list[OutputItem] = []
    for entry in raw_outputs:
        if isinstance(entry, str):
            p = Path(entry)
            if not p.is_absolute():
                p = base_dir / p
            items.append(OutputItem(path=str(p.resolve())))
        elif isinstance(entry, dict):
            raw_path = entry.get("path") or entry.get("file") or ""
            p = Path(raw_path)
            if raw_path and not p.is_absolute():
                p = base_dir / p
            pos = entry.get("caption_position", "above")
            if pos not in ("above", "below"):
                pos = "above"
            items.append(
                OutputItem(
                    path=str(p.resolve()) if raw_path else "",
                    caption=str(entry.get("caption", "")),
                    caption_position=pos,
                )
            )
    return [it for it in items if it.path]


def normalize_experiments(
    raw_items: list[dict[str, Any]],
    base_dir: Path,
    sort_entries: bool = True,
) -> list[Experiment]:
    """Convert raw experiment dicts into normalized Experiment objects."""
    experiments: list[Experiment] = []
    for idx, item in enumerate(raw_items, start=1):
        raw_custom = item.get("custom_sections") or {}
        clean_custom = {str(k): str(v) for k, v in raw_custom.items() if str(v).strip()} if isinstance(raw_custom, dict) else {}
        raw_blocks = item.get("content_blocks") or {}
        clean_blocks = {str(k): list(v) for k, v in raw_blocks.items() if isinstance(v, list) and v} if isinstance(raw_blocks, dict) else {}
        raw_fmts = item.get("section_formats") or {}
        clean_fmts = {str(k): str(v) for k, v in raw_fmts.items() if str(v).strip()} if isinstance(raw_fmts, dict) else {}
        raw_aim_style = item.get("aim_style") or {}
        clean_aim_style = dict(raw_aim_style) if isinstance(raw_aim_style, dict) else {}
        raw_manual = item.get("manual_layout") or {}
        clean_manual = dict(raw_manual) if isinstance(raw_manual, dict) else {}
        exp = Experiment(
            cycle=int(item.get("cycle", 1)),
            experiment=int(item.get("experiment", idx)),
            title=str(item.get("title", f"Experiment {idx}")).strip(),
            aim=str(item.get("aim", "")).strip(),
            program=_parse_program(item.get("program"), base_dir),
            outputs=_parse_outputs(item.get("outputs", []), base_dir),
            date=str(item.get("date", "")).strip(),
            result=str(item.get("result", "")).strip(),
            custom_sections=clean_custom,
            content_blocks=clean_blocks,
            section_formats=clean_fmts,
            aim_style=clean_aim_style,
            aim_html=str(item.get("aim_html", "")),
            experiment_desc_html=str(item.get("experiment_desc_html", "")),
            program_notes_html=str(item.get("program_notes_html", "")),
            output_html=str(item.get("output_html", "")),
            manual_layout=clean_manual,
        )
        experiments.append(exp)
    if sort_entries:
        experiments.sort(key=lambda e: (e.cycle, e.experiment))
    return experiments


def load_experiments(source: str | Path | list[dict[str, Any]], base_dir: Path | None = None, sort_entries: bool = True) -> list[Experiment]:
    """Load experiments from a Python list, a .json file, or a .py file defining `experiments`."""
    if isinstance(source, list):
        return normalize_experiments(source, base_dir or Path.cwd(), sort_entries=sort_entries)

    path = Path(source).resolve()
    if not path.exists():
        raise FileNotFoundError(f"Experiments input file not found: {path}")

    resolved_base = base_dir or path.parent
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        raw_list = data["experiments"] if isinstance(data, dict) else data
        return normalize_experiments(raw_list, resolved_base, sort_entries=sort_entries)

    if path.suffix.lower() == ".py":
        spec = importlib.util.spec_from_file_location("user_experiments", path)
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot load Python file: {path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        if not hasattr(module, "experiments"):
            raise AttributeError(f"{path} must define an `experiments` list.")
        return normalize_experiments(module.experiments, resolved_base, sort_entries=sort_entries)

    raise ValueError(f"Unsupported input file format: {path.suffix} (use .json or .py)")


def save_experiments_json(experiments: list[Experiment], target_path: str | Path) -> None:
    """Save experiments list to a JSON file."""
    path = Path(target_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"experiments": [e.to_dict() for e in experiments]}
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
