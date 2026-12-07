"""XeLaTeX locator and non-interactive compilation runner with structured error diagnostics."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any


class LatexCompileError(RuntimeError):
    """Raised when XeLaTeX fails to compile a .tex file."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.details = details or {}


def find_latex_engine(engine: str = "xelatex") -> str:
    """Locate xelatex/pdflatex/lualatex on PATH or standard Windows install locations."""
    found = shutil.which(engine)
    if found:
        return found

    exe_name = f"{engine}.exe" if os.name == "nt" and not engine.endswith(".exe") else engine
    candidates = [
        Path.home() / "AppData" / "Local" / "Programs" / "MiKTeX" / "miktex" / "bin" / "x64" / exe_name,
        Path(r"C:\Program Files\MiKTeX\miktex\bin\x64") / exe_name,
        Path(r"C:\Program Files (x86)\MiKTeX\miktex\bin\x64") / exe_name,
    ]
    for texlive_root in (Path(r"C:\texlive"),):
        if texlive_root.exists():
            for year_dir in sorted(texlive_root.iterdir(), reverse=True):
                candidates.append(year_dir / "bin" / "windows" / exe_name)
                candidates.append(year_dir / "bin" / "win32" / exe_name)

    for cand in candidates:
        if cand.is_file():
            return str(cand)

    raise FileNotFoundError(
        f"Could not find '{engine}'. Please install MiKTeX or TeX Live and ensure '{engine}' is on PATH."
    )


def _parse_latex_error(stdout: str, log_text: str, tex_name: str, exit_code: int, cmd_str: str) -> dict[str, Any]:
    """Extract a readable reason, location, and suggestion from LaTeX output."""
    combined = f"{stdout}\n{log_text}"
    reason = f"LaTeX compilation failed for {tex_name} (exit code {exit_code})."
    location = ""
    suggestion = "Check the technical log below for details, or verify that all fonts and inputs are valid."

    # 1. Missing .sty file
    m_sty = re.search(r"File [`']([^'`]+\.sty)['`] not found", combined)
    if m_sty:
        sty = m_sty.group(1)
        reason = f"Missing LaTeX package: {sty}"
        suggestion = f"Install the '{sty.replace('.sty', '')}' package in MiKTeX Console / TeX Live, or remove the dependency."

    # 2. File-line-error location
    m_loc = re.search(r"([^\s:]+\.tex):(\d+):\s*(.+)", combined)
    if m_loc:
        location = f"{Path(m_loc.group(1)).name}, line {m_loc.group(2)}"
        if not m_sty:
            reason = m_loc.group(3).strip()

    # 3. Fontspec error
    m_font = re.search(r"fontspec error:[^\n]*\n[^\n]*\"([^\"]+)\"", combined, re.IGNORECASE)
    if m_font:
        reason = f"Font not found on system: {m_font.group(1)}"
        suggestion = "Select an installed system font (e.g. Times New Roman, Calibri, Arial) in Page Design."

    # 4. Undefined control sequence
    if "Undefined control sequence" in combined and not m_sty:
        reason = "Undefined LaTeX command in generated document."
        suggestion = "Check custom math formulas or headings for invalid LaTeX commands."

    log_lines = log_text.splitlines()
    tail = "\n".join(log_lines[-60:]) if log_lines else stdout[-2000:]
    return {
        "reason": reason,
        "location": location,
        "suggestion": suggestion,
        "command": cmd_str,
        "exit_code": exit_code,
        "technical_log": tail,
    }


def compile_tex(
    tex_path: Path,
    output_dir: Path,
    engine: str = "xelatex",
    extra_args: list[str] | None = None,
    passes: int = 1,
) -> Path:
    """Compile a .tex file non-interactively with the configured LaTeX engine."""
    exe = find_latex_engine(engine)
    args = [exe]
    req_flags = ["-interaction=nonstopmode", "-halt-on-error", "-file-line-error"]
    merged_extra = list(extra_args or [])
    for flag in req_flags:
        if flag not in merged_extra:
            merged_extra.append(flag)
    args.extend(merged_extra)
    args.extend([f"-output-directory={output_dir}", str(tex_path)])
    cmd_str = " ".join(args)

    for pass_num in range(1, passes + 1):
        proc = subprocess.run(
            args,
            cwd=str(tex_path.parent),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode != 0:
            log_path = output_dir / f"{tex_path.stem}.log"
            log_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
            details = _parse_latex_error(proc.stdout, log_text, tex_path.name, proc.returncode, cmd_str)
            details["pass"] = pass_num
            raise LatexCompileError(
                f"{details['reason']}" + (f" ({details['location']})" if details["location"] else ""),
                details=details,
            )

    pdf_path = output_dir / f"{tex_path.stem}.pdf"
    if not pdf_path.exists() or pdf_path.stat().st_size == 0:
        raise LatexCompileError(
            f"Expected PDF was not generated or is empty: {pdf_path}",
            details={
                "reason": "PDF output file was not produced.",
                "location": tex_path.name,
                "suggestion": "Verify XeLaTeX completed without errors.",
                "command": cmd_str,
                "exit_code": 0,
                "technical_log": "",
            },
        )
    return pdf_path
