/* Dedicated Full-Screen AIM Customization Workspace */

(function () {
  const S = {
    originalText: "",
    workingText: "",
    mode: "edit", // edit | preview | original
    undoStack: [],
    redoStack: [],
    style: {
      structure: "preserve",
      list_number_style: "",
      sub_bullet_style: "bullet",
      body_font: "Times New Roman",
      body_pt: 12,
      line_spacing_pt: 16,
      paragraph_spacing_pt: 4,
      list_item_spacing_pt: 3,
      indent_in: 0.5,
      body_alignment: "left",
      space_before_pt: 0,
      space_after_pt: 2,
    },
    dragLineIdx: null,
  };

  window.AimStudio = {
    open: function () {
      const aimEl = document.getElementById("aimInput");
      if (!aimEl) return;
      const curText = aimEl.value || "";
      S.originalText = window._aimOriginalSnapshot || curText;
      if (!window._aimOriginalSnapshot) window._aimOriginalSnapshot = curText;
      S.workingText = curText;
      S.undoStack = [curText];
      S.redoStack = [];
      S.mode = "edit";

      const existingStyle = window.currentAimStyle || {};
      S.style = Object.assign({
        structure: "preserve",
        list_number_style: "",
        sub_bullet_style: "bullet",
        body_font: (window.RecordSettings && window.RecordSettings.config && window.RecordSettings.config.fonts.main) || "Times New Roman",
        body_pt: (window.RecordSettings && window.RecordSettings.config && window.RecordSettings.config.sizes.aim_pt) || 12,
        line_spacing_pt: (window.RecordSettings && window.RecordSettings.config && window.RecordSettings.config.sizes.aim_leading_pt) || 16,
        paragraph_spacing_pt: 4,
        list_item_spacing_pt: 3,
        indent_in: 0.5,
        body_alignment: "left",
        space_before_pt: 0,
        space_after_pt: 2,
      }, existingStyle);

      syncControlsFromState();
      renderCanvas();
      document.getElementById("aimStudioOverlay").classList.add("open");
    },
    close: function () {
      document.getElementById("aimStudioOverlay").classList.remove("open");
    },
  };

  function pushUndo(txt) {
    if (S.undoStack[S.undoStack.length - 1] !== txt) {
      S.undoStack.push(txt);
      if (S.undoStack.length > 40) S.undoStack.shift();
      S.redoStack = [];
    }
  }

  function syncControlsFromState() {
    const setVal = (id, val) => { const el = document.getElementById(id); if (el) el.value = val; };
    setVal("asStructure", S.style.structure || "preserve");
    setVal("asNumStyle", S.style.list_number_style || "");
    setVal("asSubStyle", S.style.sub_bullet_style || "bullet");
    setVal("asFont", S.style.body_font || "Times New Roman");
    setVal("asFontSize", S.style.body_pt || 12);
    setVal("asAlign", S.style.body_alignment || "left");
    setVal("asLineSpacing", S.style.line_spacing_pt || 16);
    setVal("asParSpacing", S.style.paragraph_spacing_pt ?? 4);
    setVal("asItemSpacing", S.style.list_item_spacing_pt ?? 3);
    setVal("asIndent", S.style.indent_in ?? 0.5);
    setVal("asSpaceBefore", S.style.space_before_pt ?? 0);
    setVal("asSpaceAfter", S.style.space_after_pt ?? 2);

    document.querySelectorAll("[data-as-tab]").forEach((b) => {
      b.classList.toggle("active", b.dataset.asTab === S.mode);
    });
  }

  function formatNumberMarker(n, style) {
    if (style === "none") return "";
    if (style === "01") return String(n).padStart(2, "0") + ".";
    if (style === "(1)") return `(${n})`;
    if (style === "A") return String.fromCharCode(64 + ((n - 1) % 26) + 1) + ".";
    if (style === "a") return String.fromCharCode(96 + ((n - 1) % 26) + 1) + ".";
    const romans = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"];
    if (style === "I") return (romans[n - 1] || n) + ".";
    if (style === "i") return String(romans[n - 1] || n).toLowerCase() + ".";
    return `${n}.`;
  }

  function formatSubBulletChar(subStyle) {
    if (subStyle === "circle") return "◦";
    if (subStyle === "square") return "▪";
    if (subStyle === "dash") return "–";
    return "•";
  }

  function escapeHtml(str) {
    return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  function renderRichInlineHtml(str) {
    let h = escapeHtml(str);
    h = h.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    h = h.replace(/__([^_]+)__/g, "<u>$1</u>");
    h = h.replace(/\*([^*]+)\*/g, "<em>$1</em>");
    return h;
  }

  function buildPaperPreviewHtml(text) {
    const lines = text.replace(/\r\n/g, "\n").split("\n");
    const st = S.style;
    const indentPx = Math.round((st.indent_in || 0.5) * 48);
    const parMb = `${st.paragraph_spacing_pt ?? 4}px`;
    const itemMb = `${st.list_item_spacing_pt ?? 3}px`;
    const subChar = formatSubBulletChar(st.sub_bullet_style);

    let html = `<div style="font-family:'${st.body_font}',serif; font-size:${st.body_pt}pt; line-height:${st.line_spacing_pt}pt; text-align:${st.body_alignment}; padding-left:${indentPx}px;">`;
    let numCounter = 0;

    lines.forEach((raw) => {
      const s = raw.trim();
      if (!s) {
        html += `<div style="height:${parMb};"></div>`;
        return;
      }
      const nm = raw.match(/^(\s*)(\d+|[a-zA-Z])\.\s+(.*)$/);
      const bm = raw.match(/^(\s*)(?:[-*•●◦▪–—])\s*(.*)$/);
      if (nm) {
        numCounter += 1;
        const marker = st.list_number_style ? formatNumberMarker(numCounter, st.list_number_style) : `${nm[2]}.`;
        const padLeft = nm[1].length > 0 ? 36 : 18;
        html += `<div style="padding-left:${padLeft}px; margin-bottom:${itemMb}; display:flex; gap:6px;">
          <span style="min-width:20px;">${escapeHtml(marker)}</span>
          <span>${renderRichInlineHtml(nm[3])}</span>
        </div>`;
      } else if (bm) {
        const padLeft = bm[1].length > 0 || numCounter > 0 ? 38 : 18;
        html += `<div style="padding-left:${padLeft}px; margin-bottom:${itemMb}; display:flex; gap:7px;">
          <span>${subChar}</span>
          <span>${renderRichInlineHtml(bm[2])}</span>
        </div>`;
      } else {
        numCounter = 0;
        html += `<p style="margin:0 0 ${parMb};">${renderRichInlineHtml(s)}</p>`;
      }
    });

    html += `</div>`;
    return html;
  }

  function renderCanvas() {
    const editPane = document.getElementById("asEditPane");
    const previewPane = document.getElementById("asPreviewPane");
    const origPane = document.getElementById("asOriginalPane");

    editPane.style.display = S.mode === "edit" ? "block" : "none";
    previewPane.style.display = S.mode === "preview" ? "block" : "none";
    origPane.style.display = S.mode === "original" ? "block" : "none";

    if (S.mode === "edit") {
      const ta = document.getElementById("asEditorTextarea");
      if (ta.value !== S.workingText) ta.value = S.workingText;
      renderLineItemsOrganizer();
    } else if (S.mode === "preview") {
      document.getElementById("asPaperPreview").innerHTML =
        `<div style="font-weight:700; font-size:14pt; margin-bottom:${S.style.space_after_pt ?? 2}pt; margin-top:${S.style.space_before_pt ?? 0}pt;">AIM:</div>` +
        buildPaperPreviewHtml(S.workingText);
    } else if (S.mode === "original") {
      document.getElementById("asOriginalBox").textContent = S.originalText || "(No original text)";
    }
  }

  function renderLineItemsOrganizer() {
    const listEl = document.getElementById("asLineOrganizer");
    if (!listEl) return;
    const lines = S.workingText.replace(/\r\n/g, "\n").split("\n");
    listEl.innerHTML = "";
    lines.forEach((line, idx) => {
      if (!line.trim()) return;
      const row = document.createElement("div");
      row.className = "section-item-card";
      row.draggable = true;
      row.style.padding = "5px 8px";
      row.style.marginBottom = "4px";
      row.ondragstart = () => { S.dragLineIdx = idx; };
      row.ondragover = (e) => e.preventDefault();
      row.ondrop = () => {
        if (S.dragLineIdx !== null && S.dragLineIdx !== idx) {
          pushUndo(S.workingText);
          const arr = S.workingText.replace(/\r\n/g, "\n").split("\n");
          const [moved] = arr.splice(S.dragLineIdx, 1);
          arr.splice(idx, 0, moved);
          S.workingText = arr.join("\n");
          S.dragLineIdx = null;
          renderCanvas();
        }
      };

      const isBullet = /^\s*[-*•]/.test(line);
      const isNum = /^\s*\d+\./.test(line);
      const isIndent = /^\s{2,}/.test(line);
      row.innerHTML = `
        <div style="display:flex; align-items:center; justify-content:space-between; gap:6px;">
          <span style="display:flex; align-items:center; gap:6px; min-width:0; flex:1;">
            <span class="drag-handle">☰</span>
            <span class="badge">${isNum ? "Num" : (isBullet ? "Bullet" : "Para")}</span>
            <span style="font-size:0.8rem; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${escapeHtml(line.trim())}</span>
          </span>
          <span style="display:flex; gap:3px; flex-shrink:0;">
            <button type="button" class="btn btn-sm" data-li-indent="${idx}" title="Indent">→</button>
            <button type="button" class="btn btn-sm" data-li-outdent="${idx}" title="Outdent" ${!isIndent ? "disabled" : ""}>←</button>
            <button type="button" class="btn btn-sm" data-li-toggle="${idx}" title="Toggle Bullet / Number">•/1.</button>
            <button type="button" class="btn btn-sm btn-danger" data-li-del="${idx}" title="Remove">✕</button>
          </span>
        </div>
      `;
      row.querySelector("[data-li-indent]").onclick = () => modifyLine(idx, (l) => "  " + l);
      row.querySelector("[data-li-outdent]").onclick = () => modifyLine(idx, (l) => l.replace(/^\s{1,2}/, ""));
      row.querySelector("[data-li-toggle]").onclick = () => modifyLine(idx, (l) => {
        const clean = l.replace(/^(\s*)(?:\d+[.)]\s+|[-*•]\s+)/, "$1");
        if (/^\s*[-*•]/.test(l)) return clean.replace(/^(\s*)/, "$11. ");
        return clean.replace(/^(\s*)/, "$1- ");
      });
      row.querySelector("[data-li-del]").onclick = () => {
        pushUndo(S.workingText);
        const arr = S.workingText.replace(/\r\n/g, "\n").split("\n");
        arr.splice(idx, 1);
        S.workingText = arr.join("\n");
        renderCanvas();
      };
      listEl.appendChild(row);
    });
  }

  function modifyLine(idx, fn) {
    pushUndo(S.workingText);
    const arr = S.workingText.replace(/\r\n/g, "\n").split("\n");
    arr[idx] = fn(arr[idx]);
    S.workingText = arr.join("\n");
    renderCanvas();
  }

  function applyStructureTransform(mode) {
    if (mode === "preserve") return;
    pushUndo(S.workingText);
    const lines = S.workingText.replace(/\r\n/g, "\n").split("\n").map((l) => l.trim()).filter(Boolean);
    const strip = (l) => l.replace(/^(?:\d+[.)]\s+|\([a-zA-Z0-9]+\)\s+|[a-zA-Z0-9]+[.)]\s+|[-*•●◦▪➢–—]\s+)/, "").trim();
    if (mode === "plain") {
      S.workingText = lines.map(strip).join("\n\n");
    } else if (mode === "numbered") {
      S.workingText = lines.map((l, i) => `${i + 1}. ${strip(l)}`).join("\n");
    } else if (mode === "bulleted") {
      S.workingText = lines.map((l) => `- ${strip(l)}`).join("\n");
    } else if (mode === "nested") {
      let n = 0;
      S.workingText = lines.map((l, i) => {
        if (i === 0 && !/^\d+\./.test(l)) return strip(l);
        if (/^\d+\./.test(l) || l.endsWith(":")) { n++; return `${n}. ${strip(l)}`; }
        return `  - ${strip(l)}`;
      }).join("\n");
    } else if (mode === "qa" && lines.length > 1) {
      S.workingText = [`1. ${strip(lines[0])}`, ...lines.slice(1).map((l) => `  - ${strip(l)}`)].join("\n");
    }
    renderCanvas();
  }

  document.addEventListener("DOMContentLoaded", () => {
    const overlay = document.getElementById("aimStudioOverlay");
    if (!overlay) return;

    document.querySelectorAll("[data-as-tab]").forEach((btn) => {
      btn.onclick = () => { S.mode = btn.dataset.asTab; syncControlsFromState(); renderCanvas(); };
    });

    const ta = document.getElementById("asEditorTextarea");
    ta.oninput = (e) => { S.workingText = e.target.value; renderLineItemsOrganizer(); };
    ta.onblur = () => pushUndo(S.workingText);

    const wrapSel = (b, a) => {
      pushUndo(S.workingText);
      const s = ta.selectionStart, e = ta.selectionEnd;
      const sel = ta.value.slice(s, e) || "text";
      ta.value = ta.value.slice(0, s) + b + sel + a + ta.value.slice(e);
      S.workingText = ta.value;
      ta.focus();
    };
    document.getElementById("asBtnBold").onclick = () => wrapSel("**", "**");
    document.getElementById("asBtnItalic").onclick = () => wrapSel("*", "*");
    document.getElementById("asBtnUnder").onclick = () => wrapSel("__", "__");
    document.getElementById("asBtnUndo").onclick = () => {
      if (S.undoStack.length > 1) {
        S.redoStack.push(S.undoStack.pop());
        S.workingText = S.undoStack[S.undoStack.length - 1];
        renderCanvas();
      }
    };
    document.getElementById("asBtnRedo").onclick = () => {
      if (S.redoStack.length) {
        S.workingText = S.redoStack.pop();
        S.undoStack.push(S.workingText);
        renderCanvas();
      }
    };
    document.getElementById("asBtnAddItem").onclick = () => {
      pushUndo(S.workingText);
      S.workingText = (S.workingText ? S.workingText + "\n" : "") + "- New item";
      renderCanvas();
    };
    document.getElementById("asBtnSplitPara").onclick = () => {
      pushUndo(S.workingText);
      S.workingText = S.workingText.replace(/([.!?])\s+/g, "$1\n\n");
      renderCanvas();
    };
    document.getElementById("asBtnMergePara").onclick = () => {
      pushUndo(S.workingText);
      S.workingText = S.workingText.replace(/\n{2,}/g, " ");
      renderCanvas();
    };

    document.getElementById("asStructure").onchange = (e) => {
      S.style.structure = e.target.value;
      applyStructureTransform(e.target.value);
    };
    const bindStyle = (id, key, isNum = false) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.oninput = el.onchange = (e) => {
        S.style[key] = isNum ? (parseFloat(e.target.value) || 0) : e.target.value;
        if (S.mode === "preview") renderCanvas();
      };
    };
    bindStyle("asNumStyle", "list_number_style");
    bindStyle("asSubStyle", "sub_bullet_style");
    bindStyle("asFont", "body_font");
    bindStyle("asFontSize", "body_pt", true);
    bindStyle("asAlign", "body_alignment");
    bindStyle("asLineSpacing", "line_spacing_pt", true);
    bindStyle("asParSpacing", "paragraph_spacing_pt", true);
    bindStyle("asItemSpacing", "list_item_spacing_pt", true);
    bindStyle("asIndent", "indent_in", true);
    bindStyle("asSpaceBefore", "space_before_pt", true);
    bindStyle("asSpaceAfter", "space_after_pt", true);

    document.getElementById("asBtnRestoreOrig").onclick = () => {
      pushUndo(S.workingText);
      S.workingText = S.originalText;
      S.mode = "edit";
      syncControlsFromState();
      renderCanvas();
    };

    document.getElementById("asBtnAnalyze").onclick = async () => {
      document.getElementById("aimInput").value = S.workingText;
      if (window.ContentEditor) await window.ContentEditor.analyzeAimText();
    };

    document.getElementById("asBtnCancel").onclick = window.AimStudio.close;
    document.getElementById("asBtnSave").onclick = () => {
      document.getElementById("aimInput").value = S.workingText;
      window.currentAimStyle = Object.assign({}, S.style);
      if (window.updateAimMetaBadge) window.updateAimMetaBadge();
      window.AimStudio.close();
      if (window.showStatus) window.showStatus("AIM customization saved to this program!", "success");
    };
  });
})();
