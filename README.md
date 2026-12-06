# Practical Record Generator (Python + LaTeX)

A reusable Windows-ready system that generates practical record books in PDF format matching the exact layout of `web_fair_record.docx`:

- **A4 Portrait** (`210mm x 297mm`) with `0.5pt` rectangular page border inset `24pt` on every page
- **Two-sided record-book pairing**:
  - **Left-hand (even) pages**: `OUTPUT:` and screenshots (unnumbered), or bordered blank pages opposite multi-page code continuations
  - **Right-hand (odd) pages**: `Lab Cycle`, `Date`, `Experiment`, centered **16pt Bold** title, **14pt Bold** `AIM:`, `SOURCE CODE:`, and bottom-pinned `RESULT:`, numbered `1, 2, 3, ...` in **8pt Calibri** centered at the bottom
  - **Cycle cover pages**: `CYCLE 1`, `CYCLE 2`, ... centered vertically and horizontally in **36pt Bold** on odd pages (unnumbered), with automatic blank verso alignment pages when needed
- **Times New Roman** typography (`12pt` body and code with `16pt` line spacing), preserving indentation, symbols (`<`, `>`, `&`, `$`, `%`, `#`, `_`, `{`, `}`, `\`), and long line wrapping without overflow

---

## Project Structure

```text
D:\record_generator\
├── app.py                   # Local Web UI (no Python/LaTeX editing needed)
├── generate.py              # Command-line PDF generator
├── start_ui.bat             # Double-click launcher for Windows
├── record_config.json       # Modular layout, font, margin, and border settings
├── requirements.txt         # Python package dependencies
├── templates/               # LaTeX templates
│   ├── preamble_common.tex
│   ├── experiment_outputs.tex.tpl
│   ├── experiment_writeup.tex.tpl
│   └── master_book.tex.tpl
├── src/                     # Modular Python generator package
│   ├── config.py
│   ├── models.py
│   ├── latex_utils.py
│   ├── compiler.py
│   ├── layout_engine.py
│   └── validator.py
├── ui/
│   └── index.html           # Web UI page
├── sample_data/             # Ready-to-run sample experiments
├── data/                    # Saved UI experiments & uploaded screenshots
└── output/                  # Generated PDFs
```

---

## Windows Installation Instructions

### 1. Install Python (3.10+)
Download from https://www.python.org/downloads/ and check **"Add Python to PATH"**.

### 2. Install MiKTeX (for `xelatex`)
Download **MiKTeX** for Windows from https://miktex.org/download.
During or after setup, ensure `xelatex` works in PowerShell / VS Code terminal:
```powershell
xelatex --version
```
Required LaTeX packages (`geometry`, `fontspec`, `tikz`, `fancyhdr`, `graphicx`, `enumitem`, `listings`, `xcolor`, `ragged2e`) are included with standard MiKTeX/TeX Live.

### 3. Install Python Dependencies
Open `D:\record_generator` in VS Code Terminal (PowerShell) and run:
```powershell
pip install -r requirements.txt
```

---

## Option 1: Using the Web Studio Interface (Recommended)

You do **not** need to edit Python or LaTeX files:

1. Double-click **`start_ui.bat`** (or run `python app.py` in VS Code terminal).
2. Your browser will open `http://127.0.0.1:5050`.
3. Use the **Guided 8-Step Workflow** or **Sidebar Navigation**:
   - **Dashboard**: View cycle/program counts, recent programs, and latest PDF status.
   - **Program Editor**: Search programs, edit AIM/questions (with Rich Text, `.docx`/`.pdf`/Image OCR upload, AI structure analysis, and Custom Content Blocks), write code in the syntax-highlighted **Source Code Editor**, and upload/paste (`Ctrl+V`) or drag-and-drop **Output** screenshots.
   - **Customization Studio**: Switch between **Beginner** and **Advanced** modes, apply or save **Presets**, reorder/add/hide **Headings & Sections**, configure **Page Numbering**, **Visual Margins**, **Typography**, **Cycle Dividers**, and **Pagination**.
   - **Live PDF Preview**: Inspect rendered PDF pages with thumbnails, zoom, fullscreen, prev/next navigation, and layout overflow warnings.
4. Click **Generate PDF** (`Ctrl+Enter`) and **Download PDF**.

The generated PDF is saved to `output/practical_record.pdf`.

---

## Option 2: Adding Experiments via Python (`experiments.py`) or JSON

Create or edit a Python file (for example `my_experiments.py`):

```python
experiments = [
    {
        "cycle": 1,
        "experiment": 1,
        "title": "Sample Experiment",
        "date": "18/09/2025",        # Optional
        "aim": "Enter the aim here.",
        "program": "experiment1.txt", # File path OR raw code string OR list of {"filename": ..., "code": ...}
        "outputs": ["output1.png"],   # Image path(s) OR {"path": "...", "caption": "...", "caption_position": "above"}
    }
]
```

Then run in VS Code terminal:

```powershell
python generate.py --input my_experiments.py --output output/my_record.pdf
```

To test with the included sample record:

```powershell
python generate.py --input sample_data/experiments.py --output output/sample_record.pdf --render-pages
```

---

## Customizing Formatting

Edit `record_config.json` to change margins, border inset/thickness, font family, font sizes, line spacing, default `RESULT:` text, or whether `CYCLE` cover pages are generated—without modifying Python or LaTeX code.
