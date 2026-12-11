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

from src.compiler import LatexCompileError
from src.config import DEFAULT_CONFIG, load_config, save_config
from src.content_extractor import (
    analyze_and_suggest_structure,
    extract_from_docx,
    extract_from_image,
    extract_from_pdf,
)
from src.latex_utils import normalize_source_code
from src.layout_engine import generate_record_pdf, preview_page_plan
from src.models import CodeBlock, Experiment, OutputItem, load_experiments, save_experiments_json
from src.presets import (
    delete_heading_template,
    delete_user_preset,
    get_preset_by_id,
    list_all_presets,
    save_heading_template,
    save_user_preset,
    set_active_preset_id,
)

ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
EXPERIMENTS_FILE = DATA_DIR / "experiments.json"
PRESETS_FILE = DATA_DIR / "presets.json"
DRAFTS_FILE = DATA_DIR / "drafts.json"
REUSABLE_BLOCKS_FILE = DATA_DIR / "reusable_blocks.json"
CONFIG_FILE = ROOT_DIR / "record_config.json"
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
    cfg = load_config(CONFIG_FILE)
    return render_template("index.html", default_result=cfg["defaults"]["result_text"])


@app.route("/settings.js")
def serve_settings_js():
    return send_file(ROOT_DIR / "ui" / "settings.js", mimetype="application/javascript")


@app.route("/editor.js")
def serve_editor_js():
    return send_file(ROOT_DIR / "ui" / "editor.js", mimetype="application/javascript")


@app.route("/styles.css")
def serve_styles_css():
    return send_file(ROOT_DIR / "ui" / "styles.css", mimetype="text/css")


@app.route("/aim_studio.js")
def serve_aim_studio_js():
    return send_file(ROOT_DIR / "ui" / "aim_studio.js", mimetype="application/javascript")


@app.route("/word_editor.js")
def serve_word_editor_js():
    return send_file(ROOT_DIR / "ui" / "word_editor.js", mimetype="application/javascript")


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
        "custom_sections": exp_data.get("custom_sections", {}),
        "content_blocks": exp_data.get("content_blocks", {}),
        "section_formats": exp_data.get("section_formats", {}),
        "aim_style": exp_data.get("aim_style", {}),
        "aim_html": str(exp_data.get("aim_html", "")),
        "experiment_desc_html": str(exp_data.get("experiment_desc_html", "")),
        "program_notes_html": str(exp_data.get("program_notes_html", "")),
        "output_html": str(exp_data.get("output_html", "")),
        "manual_layout": exp_data.get("manual_layout", {}),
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
        mime = (f.mimetype or "").lower()
        if not raw_name:
            ext = mime_ext.get(mime, ".png")
            raw_name = f"pasted_image{ext}"
        safe = secure_filename(raw_name) or "pasted_image.png"
        unique_name = f"{uuid.uuid4().hex[:8]}_{safe}"
        dest = UPLOADS_DIR / unique_name
        if mime == "image/svg+xml" or dest.suffix.lower() in (".svg", ".svgxml"):
            svg_bytes = f.read()
            dest = dest.with_suffix(".png")
            with fitz.open(stream=svg_bytes, filetype="svg") as svg_doc:
                svg_doc[0].get_pixmap(dpi=200).save(str(dest))
        else:
            f.save(str(dest))
        rel_path = dest.relative_to(ROOT_DIR).as_posix()
        uploaded.append({"path": rel_path, "original_name": dest.name})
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
        if not pdf_path.exists() or pdf_path.stat().st_size == 0:
            return jsonify({"error": "PDF generation produced an empty file."}), 500
        with fitz.open(pdf_path) as d:
            page_count = len(d)
        return jsonify(
            {
                "status": "ok",
                "pdf_path": str(pdf_path),
                "page_count": page_count,
            }
        )
    except LatexCompileError as exc:
        return jsonify({"error": str(exc), "details": exc.details}), 500
    except Exception as exc:
        return jsonify({"error": str(exc), "details": {"reason": str(exc), "technical_log": str(exc)}}), 500


@app.route("/api/download-pdf")
def api_download_pdf():
    if not OUTPUT_PDF.exists():
        return jsonify({"error": "PDF not generated yet."}), 404
    return send_file(OUTPUT_PDF, as_attachment=False, download_name="practical_record.pdf")


@app.route("/api/pdf-info")
def api_pdf_info():
    if not OUTPUT_PDF.exists():
        return jsonify({"exists": False, "page_count": 0, "warnings": []})
    from datetime import datetime
    stat = OUTPUT_PDF.stat()
    warnings: list[str] = []
    with fitz.open(OUTPUT_PDF) as doc:
        page_count = len(doc)
        # Check for potential text near right edge (simple overflow heuristic)
        for p_idx, page in enumerate(doc, start=1):
            rect = page.rect
            for block in page.get_text("blocks"):
                if block[2] > rect.width - 10:
                    warnings.append(f"Page {p_idx}: content near right margin")
                    break
    return jsonify({
        "exists": True,
        "page_count": page_count,
        "size_kb": round(stat.st_size / 1024, 1),
        "modified_at": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        "warnings": warnings[:10],
    })


@app.route("/api/pdf-page/<int:page_num>")
def api_pdf_page(page_num: int):
    if not OUTPUT_PDF.exists():
        return jsonify({"error": "PDF not generated yet."}), 404
    dpi = min(220, max(36, int(request.args.get("dpi", "130"))))
    with fitz.open(OUTPUT_PDF) as doc:
        if page_num < 1 or page_num > len(doc):
            return jsonify({"error": "Page out of range"}), 404
        page = doc[page_num - 1]
        pix = page.get_pixmap(dpi=dpi)
        import io
        return send_file(io.BytesIO(pix.tobytes("png")), mimetype="image/png")


@app.route("/api/settings", methods=["GET"])
def api_get_settings():
    cfg = load_config(CONFIG_FILE)
    pdata = list_all_presets(PRESETS_FILE)
    return jsonify({
        "config": cfg,
        "presets": pdata["presets"],
        "heading_templates": pdata["heading_templates"],
        "active_preset_id": pdata["active_preset_id"],
    })


@app.route("/api/settings", methods=["POST"])
def api_save_settings():
    payload = request.get_json(force=True)
    new_cfg = payload.get("config", payload)
    saved = save_config(new_cfg, CONFIG_FILE)
    return jsonify({"status": "ok", "config": saved})


@app.route("/api/settings/reset", methods=["POST"])
def api_reset_settings():
    saved = save_config(DEFAULT_CONFIG, CONFIG_FILE)
    set_active_preset_id(PRESETS_FILE, "original")
    return jsonify({"status": "ok", "config": saved, "active_preset_id": "original"})


@app.route("/api/presets", methods=["POST"])
def api_create_preset():
    payload = request.get_json(force=True)
    name = str(payload.get("name", "Custom Preset"))
    desc = str(payload.get("description", ""))
    cfg = payload.get("config") or load_config(CONFIG_FILE)
    preset = save_user_preset(PRESETS_FILE, name=name, config=cfg, description=desc)
    pdata = list_all_presets(PRESETS_FILE)
    return jsonify({"status": "ok", "preset": preset, "presets": pdata["presets"], "active_preset_id": pdata["active_preset_id"]})


@app.route("/api/presets/<preset_id>", methods=["PUT"])
def api_update_preset(preset_id: str):
    payload = request.get_json(force=True)
    target = get_preset_by_id(preset_id, PRESETS_FILE)
    if not target:
        return jsonify({"error": "Preset not found"}), 404
    if target.get("builtin"):
        return jsonify({"error": "Built-in presets cannot be overwritten; duplicate it instead."}), 400
    updated = save_user_preset(
        PRESETS_FILE,
        name=str(payload.get("name", target["name"])),
        description=str(payload.get("description", target.get("description", ""))),
        config=payload.get("config", target["config"]),
        preset_id=preset_id,
    )
    pdata = list_all_presets(PRESETS_FILE)
    return jsonify({"status": "ok", "preset": updated, "presets": pdata["presets"]})


@app.route("/api/presets/<preset_id>", methods=["DELETE"])
def api_delete_preset(preset_id: str):
    if not delete_user_preset(PRESETS_FILE, preset_id):
        return jsonify({"error": "Cannot delete built-in or missing preset."}), 400
    pdata = list_all_presets(PRESETS_FILE)
    return jsonify({"status": "ok", "presets": pdata["presets"], "active_preset_id": pdata["active_preset_id"]})


@app.route("/api/presets/<preset_id>/apply", methods=["POST"])
def api_apply_preset(preset_id: str):
    target = get_preset_by_id(preset_id, PRESETS_FILE)
    if not target:
        return jsonify({"error": "Preset not found"}), 404
    saved = save_config(target["config"], CONFIG_FILE)
    set_active_preset_id(PRESETS_FILE, preset_id)
    return jsonify({"status": "ok", "config": saved, "active_preset_id": preset_id})


@app.route("/api/presets/import", methods=["POST"])
def api_import_preset():
    payload = request.get_json(force=True)
    name = str(payload.get("name", "Imported Template"))
    desc = str(payload.get("description", "Imported JSON template"))
    cfg = payload.get("config") or payload
    preset = save_user_preset(PRESETS_FILE, name=name, config=cfg, description=desc)
    saved = save_config(preset["config"], CONFIG_FILE)
    pdata = list_all_presets(PRESETS_FILE)
    return jsonify({"status": "ok", "preset": preset, "config": saved, "presets": pdata["presets"], "active_preset_id": pdata["active_preset_id"]})


@app.route("/api/heading-templates", methods=["POST"])
def api_save_heading_template():
    payload = request.get_json(force=True)
    tpl = save_heading_template(PRESETS_FILE, str(payload.get("name", "Heading Template")), payload.get("headings", {}))
    pdata = list_all_presets(PRESETS_FILE)
    return jsonify({"status": "ok", "template": tpl, "heading_templates": pdata["heading_templates"]})


@app.route("/api/heading-templates/<tpl_id>", methods=["DELETE"])
def api_delete_heading_template(tpl_id: str):
    if not delete_heading_template(PRESETS_FILE, tpl_id):
        return jsonify({"error": "Heading template not found"}), 404
    pdata = list_all_presets(PRESETS_FILE)
    return jsonify({"status": "ok", "heading_templates": pdata["heading_templates"]})


@app.route("/api/preview-numbering", methods=["POST"])
def api_preview_numbering():
    payload = request.get_json(silent=True) or {}
    cfg = payload.get("config") or load_config(CONFIG_FILE)
    if EXPERIMENTS_FILE.exists():
        exps = load_experiments(EXPERIMENTS_FILE, base_dir=ROOT_DIR, sort_entries=True)
    else:
        exps = []
    plan = preview_page_plan(exps, cfg)
    return jsonify({"pages": plan})


@app.route("/api/extract-content", methods=["POST"])
def api_extract_content():
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify({"error": "No file uploaded"}), 400
    raw = f.read()
    ext = Path(f.filename).suffix.lower()
    try:
        if ext == ".docx":
            res = extract_from_docx(raw)
        elif ext == ".pdf":
            res = extract_from_pdf(raw)
        elif ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"):
            res = extract_from_image(raw)
        elif ext in (".txt", ".md"):
            txt = raw.decode("utf-8-sig", errors="replace")
            analysis = analyze_and_suggest_structure(txt)
            res = {"text": txt, "blocks": analysis["suggested_blocks"], "source_type": "text"}
        else:
            return jsonify({"error": f"Unsupported file type: {ext}. Use .docx, .pdf, .png, .jpg, or .txt"}), 400
        return jsonify({"status": "ok", **res})
    except Exception as exc:
        return jsonify({"error": f"Extraction failed: {exc}"}), 500


@app.route("/api/analyze-question", methods=["POST"])
def api_analyze_question():
    payload = request.get_json(force=True)
    text = str(payload.get("text", ""))
    return jsonify(analyze_and_suggest_structure(text))


@app.route("/api/experiments/<int:idx>/duplicate", methods=["POST"])
def api_duplicate_experiment(idx: int):
    items = _read_store()
    if idx < 0 or idx >= len(items):
        return jsonify({"error": "Invalid experiment index"}), 404
    import copy
    dup = copy.deepcopy(items[idx])
    dup["title"] = f"{dup.get('title', 'Experiment')} (Copy)"
    dup["experiment"] = max((e.get("experiment", 0) for e in items), default=0) + 1
    items.append(dup)
    saved = _write_store(items)
    return jsonify({"status": "ok", "experiments": saved})


@app.route("/api/drafts", methods=["GET"])
def api_list_drafts():
    import json
    if not DRAFTS_FILE.exists():
        return jsonify({"drafts": []})
    return jsonify({"drafts": json.loads(DRAFTS_FILE.read_text(encoding="utf-8"))})


@app.route("/api/drafts", methods=["POST"])
def api_save_draft():
    import json
    from datetime import datetime
    payload = request.get_json(force=True)
    drafts = json.loads(DRAFTS_FILE.read_text(encoding="utf-8")) if DRAFTS_FILE.exists() else []
    entry = {
        "id": uuid.uuid4().hex[:8],
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "label": str(payload.get("label", "Auto-saved Draft")),
        "experiment": payload.get("experiment", {}),
    }
    drafts.insert(0, entry)
    drafts = drafts[:25]
    DRAFTS_FILE.write_text(json.dumps(drafts, indent=2, ensure_ascii=False), encoding="utf-8")
    return jsonify({"status": "ok", "draft": entry, "drafts": drafts})


@app.route("/api/reusable-blocks", methods=["GET"])
def api_list_reusable_blocks():
    import json
    if not REUSABLE_BLOCKS_FILE.exists():
        return jsonify({"blocks": []})
    return jsonify({"blocks": json.loads(REUSABLE_BLOCKS_FILE.read_text(encoding="utf-8"))})


@app.route("/api/reusable-blocks", methods=["POST"])
def api_save_reusable_block():
    import json
    payload = request.get_json(force=True)
    blocks = json.loads(REUSABLE_BLOCKS_FILE.read_text(encoding="utf-8")) if REUSABLE_BLOCKS_FILE.exists() else []
    entry = {
        "id": uuid.uuid4().hex[:8],
        "name": str(payload.get("name", "Reusable Block")).strip() or "Reusable Block",
        "block": payload.get("block", {}),
    }
    blocks.append(entry)
    REUSABLE_BLOCKS_FILE.write_text(json.dumps(blocks, indent=2, ensure_ascii=False), encoding="utf-8")
    return jsonify({"status": "ok", "block": entry, "blocks": blocks})


@app.route("/api/reusable-blocks/<block_id>", methods=["DELETE"])
def api_delete_reusable_block(block_id: str):
    import json
    if not REUSABLE_BLOCKS_FILE.exists():
        return jsonify({"blocks": []})
    blocks = json.loads(REUSABLE_BLOCKS_FILE.read_text(encoding="utf-8"))
    blocks = [b for b in blocks if b.get("id") != block_id]
    REUSABLE_BLOCKS_FILE.write_text(json.dumps(blocks, indent=2, ensure_ascii=False), encoding="utf-8")
    return jsonify({"status": "ok", "blocks": blocks})


def main() -> None:
    port = int(os.environ.get("RECORD_UI_PORT", "5050"))
    url = f"http://127.0.0.1:{port}"
    print(f"Starting Practical Record Generator UI at {url}")
    threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    app.run(host="127.0.0.1", port=port, debug=False)


if __name__ == "__main__":
    main()
