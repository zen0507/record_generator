"""CLI entry point for generating the formatted Practical Record Book PDF."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.config import load_config
from src.layout_engine import generate_record_pdf
from src.models import load_experiments
from src.validator import render_pdf_pages


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate a formatted Practical Record Book PDF using Python and XeLaTeX."
    )
    parser.add_argument(
        "-i",
        "--input",
        default=None,
        help="Path to experiments .json or .py file (default: data/experiments.json or experiments.py).",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="output/practical_record.pdf",
        help="Output PDF file path (default: output/practical_record.pdf).",
    )
    parser.add_argument(
        "-c",
        "--config",
        default="record_config.json",
        help="Path to record_config.json (default: record_config.json).",
    )
    parser.add_argument(
        "--no-sort",
        action="store_true",
        help="Keep experiments in input order instead of sorting by (cycle, experiment).",
    )
    parser.add_argument(
        "--render-pages",
        action="store_true",
        help="Also render each PDF page to PNG in output/rendered_pages/.",
    )
    parser.add_argument(
        "--keep-build",
        default=None,
        help="Optional directory to keep intermediate .tex and Pass-1 PDF files for inspection.",
    )

    args = parser.parse_args()
    root = Path(__file__).resolve().parent

    if args.input:
        input_path = Path(args.input)
        if not input_path.is_absolute():
            input_path = root / input_path
    else:
        candidates = [
            root / "data" / "experiments.json",
            root / "experiments.py",
            root / "sample_data" / "experiments.py",
        ]
        input_path = next((p for p in candidates if p.exists()), candidates[-1])

    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = root / config_path

    output_path = Path(args.output)
    if not output_path.is_absolute():
        output_path = root / output_path

    print(f"Loading config: {config_path}")
    cfg = load_config(config_path)

    print(f"Loading experiments: {input_path}")
    experiments = load_experiments(input_path, sort_entries=not args.no_sort)
    print(f"Loaded {len(experiments)} experiment(s). Compiling PDF...")

    pdf_path = generate_record_pdf(
        experiments=experiments,
        output_pdf_path=output_path,
        config=cfg,
        templates_dir=root / "templates",
        keep_build_dir=args.keep_build,
    )
    print(f"Generated PDF: {pdf_path}")

    if args.render_pages:
        pages_dir = output_path.parent / "rendered_pages"
        saved = render_pdf_pages(pdf_path, pages_dir)
        print(f"Rendered {len(saved)} PNG page(s) to {pages_dir}")


if __name__ == "__main__":
    main()
