/* Simple Microsoft Word-Style AIM Document Editor */

(function () {
  const ST = {
    tab: "editor", // editor | preview | original
    originalText: "",
    defaults: {
      body_font: "Times New Roman",
      body_pt: 12,
      line_spacing_pt: 16,
      paragraph_spacing_pt: 4,
      body_alignment: "left",
    },
  };

  function escapeHtml(str) {
    return String(str || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  /* Convert plain-text AIM (paragraphs, 1. items, nested -/o bullets) into semantic Word HTML */
  function plainTextToWordHtml(text) {
    if (!text || !text.trim()) return "<p><br></p>";
    const lines = text.replace(/\r\n/g, "\n").replace(/\r/g, "\n").split("\n");
    const out = [];
    let inOl = false;
    let inLi = false;
    let inNestedUl = false;
    let inTopUl = false;

    const closeNestedUl = () => {
      if (inNestedUl) { out.push("</ul>"); inNestedUl = false; }
    };
    const closeLi = () => {
      closeNestedUl();
      if (inLi) { out.push("</li>"); inLi = false; }
    };
    const closeAllLists = () => {
      closeLi();
      if (inOl) { out.push("</ol>"); inOl = false; }
      if (inTopUl) { out.push("</ul>"); inTopUl = false; }
    };

    for (const raw of lines) {
      const s = raw.trim();
      if (!s) continue;

      const numMatch = raw.match(/^(\s*)(\d+|[a-zA-Z])[.)]\s+(.*)$/);
      const bulMatch = raw.match(/^(\s*)(?:[-*•●◦▪➢–—]|o\s)\s*(.*)$/);

      if (numMatch) {
        if (inTopUl) { out.push("</ul>"); inTopUl = false; }
        closeLi();
        if (!inOl) { out.push("<ol>"); inOl = true; }
        out.push(`<li>${escapeHtml(numMatch[3].trim())}`);
        inLi = true;
      } else if (bulMatch) {
        const body = escapeHtml(bulMatch[2].trim());
        if (inOl && inLi) {
          if (!inNestedUl) { out.push('<ul type="circle">'); inNestedUl = true; }
          out.push(`<li>${body}</li>`);
        } else {
          if (inOl) closeAllLists();
          if (!inTopUl) { out.push("<ul>"); inTopUl = true; }
          out.push(`<li>${body}</li>`);
        }
      } else {
        closeAllLists();
        out.push(`<p>${escapeHtml(s)}</p>`);
      }
    }
    closeAllLists();
    return out.join("");
  }

  function applyFontSizeToSelection(ptStr) {
    const ed = document.getElementById("wordEditor");
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount || sel.isCollapsed) return;
    document.execCommand("fontSize", false, "7");
    ed.querySelectorAll('font[size="7"]').forEach((f) => {
      const span = document.createElement("span");
      span.style.fontSize = ptStr;
      span.innerHTML = f.innerHTML;
      f.replaceWith(span);
    });
  }

  function applyLineHeightToSelection(lh) {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount) return;
    let node = sel.anchorNode;
    while (node && node !== document.getElementById("wordEditor")) {
      if (node.nodeType === 1 && /^(P|DIV|LI|H1|H2|H3|H4)$/.test(node.tagName)) {
        node.style.lineHeight = lh;
        break;
      }
      node = node.parentNode;
    }
  }

  function styleClosestList(tagName, attrVal) {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount) return;
    let node = sel.anchorNode;
    while (node && node !== document.getElementById("wordEditor")) {
      if (node.nodeType === 1 && node.tagName === tagName) {
        node.setAttribute("type", attrVal);
        if (tagName === "UL") {
          node.style.listStyleType = attrVal;
        } else if (tagName === "OL") {
          const map = { "1": "decimal", "A": "upper-alpha", "a": "lower-alpha", "I": "upper-roman", "i": "lower-roman" };
          node.style.listStyleType = map[attrVal] || "decimal";
        }
        break;
      }
      node = node.parentNode;
    }
  }

  function applyDefaultsToPage() {
    const ed = document.getElementById("wordEditor");
    if (!ed) return;
    ed.style.fontFamily = `"${ST.defaults.body_font}", serif`;
    ed.style.fontSize = `${ST.defaults.body_pt}pt`;
    ed.style.lineHeight = `${ST.defaults.line_spacing_pt}pt`;
    ed.style.textAlign = ST.defaults.body_alignment || "left";
  }

  function switchTab(tab) {
    ST.tab = tab;
    document.querySelectorAll("[data-as-tab]").forEach((b) => b.classList.toggle("active", b.dataset.asTab === tab));
    document.getElementById("asEditorPane").style.display = tab === "editor" ? "block" : "none";
    document.getElementById("asPreviewPane").style.display = tab === "preview" ? "block" : "none";
    document.getElementById("asOriginalPane").style.display = tab === "original" ? "block" : "none";
    document.getElementById("wdToolbar").style.display = tab === "editor" ? "flex" : "none";

    if (tab === "preview") {
      const ed = document.getElementById("wordEditor");
      const cleanHtml = window.WordEditor?.stripEmptyListItems ? window.WordEditor.stripEmptyListItems(ed.innerHTML) : ed.innerHTML;
      document.getElementById("asPaperPreview").innerHTML =
        `<div style="font-weight:700; font-size:14pt; margin-bottom:6pt;">AIM:</div>` +
        `<div style="padding-left:24px; font-family:'${ST.defaults.body_font}',serif; font-size:${ST.defaults.body_pt}pt; line-height:${ST.defaults.line_spacing_pt}pt; text-align:${ST.defaults.body_alignment};">${cleanHtml}</div>`;
    } else if (tab === "original") {
      document.getElementById("asOriginalBox").textContent = ST.originalText || "(No original text)";
    }
  }

  function wordHtmlToPlainText(ed) {
    // Preserve readable plain text representation for word count & fallback
    return (ed.innerText || "").replace(/\n{3,}/g, "\n\n").trim();
  }

  window.AimStudio = {
    open: function () {
      const aimEl = document.getElementById("aimInput");
      if (!aimEl) return;
      const curText = aimEl.value || "";
      ST.originalText = window._aimOriginalSnapshot || curText;
      if (!window._aimOriginalSnapshot) window._aimOriginalSnapshot = curText;

      const s = window.currentAimStyle || {};
      ST.defaults = {
        body_font: s.body_font || "Times New Roman",
        body_pt: s.body_pt || 12,
        line_spacing_pt: s.line_spacing_pt || 16,
        paragraph_spacing_pt: s.paragraph_spacing_pt ?? 4,
        body_alignment: s.body_alignment || "left",
      };

      document.getElementById("wdDefFont").value = ST.defaults.body_font;
      document.getElementById("wdDefSize").value = ST.defaults.body_pt;
      document.getElementById("wdDefLead").value = ST.defaults.line_spacing_pt;
      document.getElementById("wdDefPar").value = ST.defaults.paragraph_spacing_pt;
      document.getElementById("wdDefAlign").value = ST.defaults.body_alignment;

      const ed = document.getElementById("wordEditor");
      if (window.currentAimHtml && window.currentAimHtml.trim()) {
        ed.innerHTML = window.currentAimHtml;
      } else {
        ed.innerHTML = plainTextToWordHtml(curText);
      }
      applyDefaultsToPage();
      switchTab("editor");
      document.getElementById("aimStudioOverlay").classList.add("open");
      ed.focus();
    },
    close: function () {
      document.getElementById("wdDefaultsPopover").style.display = "none";
      document.getElementById("aimStudioOverlay").classList.remove("open");
    },
    plainTextToWordHtml,
  };

  document.addEventListener("DOMContentLoaded", () => {
    const ed = document.getElementById("wordEditor");
    if (!ed) return;

    document.querySelectorAll("[data-as-tab]").forEach((b) => {
      b.onclick = () => switchTab(b.dataset.asTab);
    });

    // Use shared WordEditor for reliable Tab / Shift+Tab nested list behavior
    if (window.WordEditor) {
      window.WordEditor.attachWordBehavior(ed);
    }

    const cmd = (c, val = null) => { ed.focus(); document.execCommand(c, false, val); };
    document.getElementById("wdUndo").onclick = () => cmd("undo");
    document.getElementById("wdRedo").onclick = () => cmd("redo");
    document.getElementById("wdBold").onclick = () => cmd("bold");
    document.getElementById("wdItalic").onclick = () => cmd("italic");
    document.getElementById("wdUnder").onclick = () => cmd("underline");
    document.getElementById("wdFontFamily").onchange = (e) => {
      let font = e.target.value;
      if (font === "__custom__") {
        font = prompt("Enter font family name (e.g. Palatino, Book Antiqua):", "Times New Roman");
        if (!font) return;
      }
      cmd("fontName", font);
    };
    document.getElementById("wdFontSize").onchange = (e) => { ed.focus(); applyFontSizeToSelection(e.target.value); };
    document.getElementById("wdForeColor").oninput = (e) => cmd("foreColor", e.target.value);
    document.getElementById("wdHighlightColor").oninput = (e) => cmd("hiliteColor", e.target.value);
    document.getElementById("wdAlignLeft").onclick = () => cmd("justifyLeft");
    document.getElementById("wdAlignCenter").onclick = () => cmd("justifyCenter");
    document.getElementById("wdAlignRight").onclick = () => cmd("justifyRight");
    document.getElementById("wdAlignJustify").onclick = () => cmd("justifyFull");
    document.getElementById("wdLineHeight").onchange = (e) => { ed.focus(); applyLineHeightToSelection(e.target.value); };
    const wdPara = document.getElementById("wdParaSpacing");
    if (wdPara) {
      wdPara.onchange = (e) => {
        if (!e.target.value) return;
        ed.focus();
        if (window.WordEditor?.applyStyleToCurrentBlock) {
          window.WordEditor.applyStyleToCurrentBlock(ed, "marginBottom", e.target.value);
        }
      };
    }

    document.getElementById("wdNumList").onclick = () => {
      cmd("insertOrderedList");
      styleClosestList("OL", document.getElementById("wdNumType").value);
    };
    document.getElementById("wdNumType").onchange = (e) => {
      ed.focus();
      styleClosestList("OL", e.target.value);
    };
    document.getElementById("wdBulList").onclick = () => {
      cmd("insertUnorderedList");
      styleClosestList("UL", document.getElementById("wdBulType").value);
    };
    document.getElementById("wdBulType").onchange = (e) => {
      ed.focus();
      styleClosestList("UL", e.target.value);
    };
    document.getElementById("wdIndent").onclick = () => {
      ed.focus();
      if (!window.WordEditor || !window.WordEditor.indentListItem(ed)) document.execCommand("indent");
    };
    document.getElementById("wdOutdent").onclick = () => {
      ed.focus();
      if (!window.WordEditor || !window.WordEditor.outdentListItem(ed)) document.execCommand("outdent");
    };

    document.getElementById("wdToggleFind").onclick = () => {
      const bar = document.getElementById("wdFindBar");
      bar.style.display = bar.style.display === "none" || !bar.style.display ? "flex" : "none";
    };
    document.getElementById("wdDoReplace").onclick = () => {
      const f = document.getElementById("wdFindInput").value;
      const r = document.getElementById("wdReplaceInput").value;
      if (!f) return;
      ed.innerHTML = ed.innerHTML.split(escapeHtml(f)).join(escapeHtml(r));
    };

    document.getElementById("wdBtnCleanup").onclick = () => {
      ed.innerHTML = plainTextToWordHtml(wordHtmlToPlainText(ed));
      if (window.showStatus) window.showStatus("Cleaned up pasted formatting.", "info");
    };

    document.getElementById("wdBtnDefaults").onclick = () => {
      const pop = document.getElementById("wdDefaultsPopover");
      pop.style.display = pop.style.display === "block" ? "none" : "block";
    };
    const bindDef = (id, key, isNum = false) => {
      document.getElementById(id).oninput = document.getElementById(id).onchange = (e) => {
        ST.defaults[key] = isNum ? (parseFloat(e.target.value) || 0) : e.target.value;
        applyDefaultsToPage();
      };
    };
    bindDef("wdDefFont", "body_font");
    bindDef("wdDefSize", "body_pt", true);
    bindDef("wdDefLead", "line_spacing_pt", true);
    bindDef("wdDefPar", "paragraph_spacing_pt", true);
    bindDef("wdDefAlign", "body_alignment");

    document.getElementById("asBtnRestoreOrig").onclick = () => {
      ed.innerHTML = plainTextToWordHtml(ST.originalText);
      switchTab("editor");
    };

    document.getElementById("asBtnCancel").onclick = window.AimStudio.close;
    document.getElementById("asBtnSave").onclick = async () => {
      const nextHtml = ed.innerHTML;
      const nextStyle = Object.assign({}, ST.defaults);
      const nextPlain = wordHtmlToPlainText(ed);
      window.currentAimHtml = nextHtml;
      window.currentAimBlocks = null; // use Word HTML as primary source
      window.currentAimStyle = nextStyle;
      document.getElementById("aimInput").value = nextPlain;
      const inlineEd = document.getElementById("aimInlineEditor");
      if (inlineEd) inlineEd.innerHTML = nextHtml || "<p><br></p>";
      if (window.updateAimMetaBadge) window.updateAimMetaBadge();
      if (window.saveCurrentProgramNow) {
        const ok = await window.saveCurrentProgramNow();
        if (!ok) return;
      }
      window.AimStudio.close();
      if (window.showStatus) window.showStatus("AIM formatting saved!", "success");
    };
  });
})();
