"""XeLaTeX locator and compilation runner for Windows."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


class LatexCompileError(RuntimeError):
    """Raised when XeLaTeX fails to compile a .tex file."""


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


def compile_tex(
    tex_path: Path,
    output_dir: Path,
    engine: str = "xelatex",
    extra_args: list[str] | None = None,
    passes: int = 1,
) -> Path:
    """Compile a .tex file with the configured LaTeX engine."""
    exe = find_latex_engine(engine)
    args = [exe]
    if extra_args:
        args.extend(extra_args)
    args.extend([f"-output-directory={output_dir}", str(tex_path)])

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
            log_tail = ""
            if log_path.exists():
                lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
                log_tail = "\n".join(lines[-40:])
            raise LatexCompileError(
                f"LaTeX compilation failed on pass {pass_num} for {tex_path.name} (exit {proc.returncode}).\n"
                f"Stdout tail:\n{proc.stdout[-1500:]}\n\nLog tail:\n{log_tail}"
            )

    pdf_path = output_dir / f"{tex_path.stem}.pdf"
    if not pdf_path.exists():
        raise LatexCompileError(f"Expected PDF was not generated: {pdf_path}")
    return pdf_path
