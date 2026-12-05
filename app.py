"""Local web UI for managing practical experiments and generating the record PDF."""

from __future__ import annotations

import os
import threading
import uuid
import webbrowser
from pathlib import Path
from typing import Any

import fitz
from flask import Flask, jsonify, render_template, request, send_file
from werkzeug.utils import secure_filename

from src.config import load_config
from src.latex_utils import normalize_source_code
from src.layout_engine import generate_record_pdf
from src.models import CodeBlock, Experiment, OutputItem, load_experiments, save_experiments_json

ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
EXPERIMENTS_FILE = DATA_DIR / "experiments.json"
OUTPUT_PDF = ROOT_DIR / "output" / "practical_record.pdf"

DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
(ROOT_DIR / "output").mkdir(parents=True, exist_ok=True)

app = Flask(__name__, template_folder=str(ROOT_DIR / "ui"))


def _read_store() -> list[dict[str, Any]]:
    if not EXPERIMENTS_FILE.exists():
        sample_json = ROOT_DIR / "sample_data" / "experiments.json"
        if sample_json.exists():
            exps = load_experiments(sample_json, sort_entries=True)
            save_experiments_json(exps, EXPERIMENTS_FILE)
        else:
            return []
    exps = load_experiments(EXPERIMENTS_FILE, sort_entries=True)
    return [e.to_dict() for e in exps]


def _write_store(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    exps = load_experiments(items, base_dir=ROOT_DIR, sort_entries=True)
    save_experiments_json(exps, EXPERIMENTS_FILE)
    return [e.to_dict() for e in exps]


@app.route("/")
def index() -> str:
    cfg = load_config(ROOT_DIR / "record_config.json")
    return render_template("index.html", default_result=cfg["defaults"]["result_text"])


@app.route("/api/experiments", methods=["GET"])
def api_list_experiments():
    items = _read_store()
    return jsonify({"experiments": items, "pdf_exists": OUTPUT_PDF.exists()})


@app.route("/api/experiments", methods=["POST"])
def api_save_experiment():
    payload = request.get_json(force=True)
    edit_index = payload.get("edit_index")
    exp_data = payload.get("experiment", {})

    items = _read_store()
    # Normalize incoming single experiment via models
    norm_prog: list[dict[str, str]] = []
    for blk in exp_data.get("program", []):
        code = normalize_source_code(blk.get("code", ""))
        if code.strip() or len(exp_data.get("program", [])) == 1:
            norm_prog.append({"filename": blk.get("filename", "").strip(), "code": code})

    clean_item = {
        "cycle": int(exp_data.get("cycle", 1)),
        "experiment": int(exp_data.get("experiment", len(items) + 1)),
        "title": str(exp_data.get("title", "")).strip(),
        "date": str(exp_data.get("date", "")).strip(),
        "aim": str(exp_data.get("aim", "")).strip(),
        "program": norm_prog if len(norm_prog) > 1 or (norm_prog and norm_prog[0]["filename"]) else (norm_prog[0]["code"] if norm_prog else ""),
        "outputs": exp_data.get("outputs", []),
        "result": str(exp_data.get("result", "")).strip(),
    }

    if edit_index is not None and 0 <= int(edit_index) < len(items):
        items[int(edit_index)] = clean_item
    else:
        items.append(clean_item)

    saved = _write_store(items)
    return jsonify({"status": "ok", "experiments": saved})


@app.route("/api/experiments/<int:idx>", methods=["DELETE"])
def api_delete_experiment(idx: int):
    items = _read_store()
    if idx < 0 or idx >= len(items):
        return jsonify({"error": "Invalid experiment index"}), 404
    items.pop(idx)
    saved = _write_store(items)
    return jsonify({"status": "ok", "experiments": saved})


@app.route("/api/upload-image", methods=["POST"])
def api_upload_image():
    files = request.files.getlist("files")
    if not files:
        return jsonify({"error": "No files uploaded"}), 400
    mime_ext = {
        "image/png": ".png",
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/webp": ".webp",
        "image/gif": ".gif",
        "image/bmp": ".bmp",
    }
    uploaded = []
    for f in files:
        raw_name = (f.filename or "").strip()
        if not raw_name:
            ext = mime_ext.get((f.mimetype or "").lower(), ".png")
            raw_name = f"pasted_image{ext}"
        safe = secure_filename(raw_name) or "pasted_image.png"
        unique_name = f"{uuid.uuid4().hex[:8]}_{safe}"
        dest = UPLOADS_DIR / unique_name
        f.save(str(dest))
        rel_path = dest.relative_to(ROOT_DIR).as_posix()
        uploaded.append({"path": rel_path, "original_name": raw_name})
    if not uploaded:
        return jsonify({"error": "No valid image files uploaded"}), 400
    return jsonify({"uploaded": uploaded})


@app.route("/api/image")
def api_serve_image():
    rel = request.args.get("path", "")
    if not rel:
        return "", 404
    target = Path(rel)
    if not target.is_absolute():
        target = (ROOT_DIR / target).resolve()
    else:
        target = target.resolve()
    # Allow serving images inside workspace only
    if not str(target).startswith(str(ROOT_DIR.resolve())) or not target.is_file():
        return "", 404
    return send_file(target)


@app.route("/api/load-sample", methods=["POST"])
def api_load_sample():
    sample_json = ROOT_DIR / "sample_data" / "experiments.json"
    if not sample_json.exists():
        return jsonify({"error": "Sample data not found"}), 404
    exps = load_experiments(sample_json, sort_entries=True)
    save_experiments_json(exps, EXPERIMENTS_FILE)
    return jsonify({"status": "ok", "experiments": [e.to_dict() for e in exps]})


@app.route("/api/generate", methods=["POST"])
def api_generate_pdf():
    if not EXPERIMENTS_FILE.exists():
        return jsonify({"error": "No experiments found. Add at least one experiment first."}), 400
    exps = load_experiments(EXPERIMENTS_FILE, base_dir=ROOT_DIR, sort_entries=True)
    if not exps:
        return jsonify({"error": "Experiment list is empty."}), 400
    cfg = load_config(ROOT_DIR / "record_config.json")
    try:
        pdf_path = generate_record_pdf(
            experiments=exps,
            output_pdf_path=OUTPUT_PDF,
            config=cfg,
            templates_dir=ROOT_DIR / "templates",
        )
        with fitz.open(pdf_path) as d:
            page_count = len(d)
        return jsonify(
            {
                "status": "ok",
                "pdf_path": str(pdf_path),
                "page_count": page_count,
            }
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/download-pdf")
def api_download_pdf():
    if not OUTPUT_PDF.exists():
        return jsonify({"error": "PDF not generated yet."}), 404
    return send_file(OUTPUT_PDF, as_attachment=False, download_name="practical_record.pdf")


def main() -> None:
    port = int(os.environ.get("RECORD_UI_PORT", "5050"))
    url = f"http://127.0.0.1:{port}"
    print(f"Starting Practical Record Generator UI at {url}")
    threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    app.run(host="127.0.0.1", port=port, debug=False)


if __name__ == "__main__":
    main()
