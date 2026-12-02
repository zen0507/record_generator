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
        return {
            "cycle": self.cycle,
            "experiment": self.experiment,
            "title": self.title,
            "date": self.date,
            "aim": self.aim,
            "program": prog_data,
            "outputs": out_data,
            "result": self.result,
        }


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
        exp = Experiment(
            cycle=int(item.get("cycle", 1)),
            experiment=int(item.get("experiment", idx)),
            title=str(item.get("title", f"Experiment {idx}")).strip(),
            aim=str(item.get("aim", "")).strip(),
            program=_parse_program(item.get("program"), base_dir),
            outputs=_parse_outputs(item.get("outputs", []), base_dir),
            date=str(item.get("date", "")).strip(),
            result=str(item.get("result", "")).strip(),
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
