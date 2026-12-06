/* Intelligent Content Editor, Question Formatter, Content Blocks, Extraction & Productivity Tools */

(function () {
  window.ContentEditor = {
    aimBlocks: [], // structured blocks for AIM when in custom block mode or after AI/extraction
    customBlocks: {}, // { sectionId: [block, ...] }
    undoStack: [],
    redoStack: [],
    reusableBlocks: [],
    drafts: [],
    deletedSectionsTrash: [], // allows restoring deleted sections!
    dragBlockIdx: null,
    dragSectionTarget: "aim",
    pendingExtract: null,
    pendingSuggestion: null,
  };

  const E = window.ContentEditor;

  async function apiJson(url, method = "GET", body = null) {
    const opts = { method, headers: {} };
    if (body !== null) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(url, opts);
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Request failed");
    return data;
  }

  /* ---------------- UNDO / REDO ---------------- */
  E.pushUndo = function () {
    const aimEl = document.getElementById("aimInput");
    if (!aimEl) return;
    const snap = JSON.stringify({
      aim: aimEl.value,
      aimBlocks: E.aimBlocks,
      customSections: window.currentCustomSections || {},
      customBlocks: E.customBlocks,
    });
    if (E.undoStack.length && E.undoStack[E.undoStack.length - 1] === snap) return;
    E.undoStack.push(snap);
    if (E.undoStack.length > 40) E.undoStack.shift();
    E.redoStack = [];
  };

  E.undo = function () {
    if (E.undoStack.length < 2) return;
    const cur = E.undoStack.pop();
    E.redoStack.push(cur);
    const prev = JSON.parse(E.undoStack[E.undoStack.length - 1]);
    E._applySnapshot(prev);
  };

  E.redo = function () {
    if (!E.redoStack.length) return;
    const next = JSON.parse(E.redoStack.pop());
    E.undoStack.push(JSON.stringify(next));
    E._applySnapshot(next);
  };

  E._applySnapshot = function (snap) {
    document.getElementById("aimInput").value = snap.aim || "";
    E.aimBlocks = snap.aimBlocks || [];
    window.currentCustomSections = snap.customSections || {};
    E.customBlocks = snap.customBlocks || {};
    E.renderBlocksList("aim", "aimBlocksContainer", E.aimBlocks);
    if (window.RecordSettings) window.RecordSettings.syncExperimentFormExtras();
  };

  /* ---------------- RICH TEXT TOOLBAR ---------------- */
  E.wrapSelection = function (textareaId, before, after) {
    const ta = document.getElementById(textareaId);
    if (!ta) return;
    E.pushUndo();
    const start = ta.selectionStart;
    const end = ta.selectionEnd;
    const sel = ta.value.slice(start, end) || "text";
    ta.value = ta.value.slice(0, start) + before + sel + after + ta.value.slice(end);
    ta.focus();
    ta.setSelectionRange(start + before.length, start + before.length + sel.length);
  };

  /* ---------------- QUESTION FORMATTING OPTIONS ---------------- */
  E.applyQuestionFormat = function (text, mode) {
    if (!text || mode === "preserve_original" || mode === "custom") return text;
    const lines = text.replace(/\r\n/g, "\n").split("\n").map((l) => l.trim()).filter(Boolean);
    if (!lines.length) return "";
    const stripMarker = (l) => l.replace(/^(?:\d+[.)]\s+|\([a-zA-Z0-9]+\)\s+|[a-zA-Z0-9]+[.)]\s+|[-*•●◦▪➢–—]\s+)/, "").trim();

    if (mode === "normal_paragraph") {
      return lines.map(stripMarker).join(" ");
    }
    if (mode === "numbered") {
      return lines.map((l, i) => `${i + 1}. ${stripMarker(l)}`).join("\n");
    }
    if (mode === "bulleted") {
      return lines.map((l) => `- ${stripMarker(l)}`).join("\n");
    }
    if (mode === "alpha_sub") {
      const letters = "abcdefghijklmnopqrstuvwxyz";
      return lines.map((l, i) => `(${letters[i % 26]}) ${stripMarker(l)}`).join("\n");
    }
    if (mode === "roman_sub") {
      const romans = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x"];
      return lines.map((l, i) => `(${romans[i] || (i + 1)}) ${stripMarker(l)}`).join("\n");
    }
    if (mode === "separate_blocks") {
      return lines.map((l, i) => `Question ${i + 1}:\n${stripMarker(l)}`).join("\n\n");
    }
    if (mode === "nested_qa") {
      if (lines.length === 1) return `1. ${stripMarker(lines[0])}`;
      const [first, ...rest] = lines;
      return [`1. ${stripMarker(first)}`, ...rest.map((r) => `  - ${stripMarker(r)}`)].join("\n");
    }
    return text;
  };

  /* ---------------- DOCUMENT / IMAGE EXTRACTION ---------------- */
  E.uploadForExtraction = async function (file) {
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    window.showStatus(`Extracting content from ${file.name}...`, "info");
    const res = await fetch("/api/extract-content", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) {
      window.showStatus(data.error || "Extraction failed", "error");
      return;
    }
    E.pendingExtract = data;
    document.getElementById("extractSourceLabel").textContent = `Source: ${data.source_type || "file"}`;
    document.getElementById("extractPreviewText").value = data.text || "";
    document.getElementById("extractWarning").textContent = data.warning || "";
    document.getElementById("extractModal").style.display = "flex";
    window.showStatus("Content extracted — review and edit before inserting.", "success");
  };

  /* ---------------- AI-ASSISTED QUESTION RECOGNITION ---------------- */
  E.analyzeAimText = async function () {
    const raw = document.getElementById("aimInput").value;
    if (!raw.trim()) {
      window.showStatus("Enter or paste an AIM / question first to analyze.", "error");
      return;
    }
    const data = await apiJson("/api/analyze-question", "POST", { text: raw });
    E.pendingSuggestion = data;
    document.getElementById("aiSummaryText").textContent = data.suggestion_summary;
    document.getElementById("aiOriginalPreview").textContent = data.original_text;
    document.getElementById("aiSuggestedPreview").innerHTML = E._blocksSummaryHtml(data.suggested_blocks);
    document.getElementById("aiModal").style.display = "flex";
  };

  E._blocksSummaryHtml = function (blocks) {
    if (!blocks || !blocks.length) return "<em>No blocks</em>";
    return blocks.map((b) => {
      if (b.type === "paragraph" || b.type === "heading" || b.type === "note") {
        return `<div class="ai-blk"><strong>[${b.type}]</strong> ${b.text}</div>`;
      }
      if (b.type === "numbered_list" || b.type === "bullet_list") {
        return `<div class="ai-blk"><strong>[${b.type}]</strong><ul>${(b.items || []).map((i) => `<li>${i}</li>`).join("")}</ul></div>`;
      }
      if (b.type === "question") {
        return `<div class="ai-blk"><strong>[question]</strong> ${b.text}<ul>${(b.subquestions || []).map((s) => `<li>${s}</li>`).join("")}</ul></div>`;
      }
      if (b.type === "table") {
        return `<div class="ai-blk"><strong>[table]</strong> ${(b.rows || []).length} row(s)</div>`;
      }
      return `<div class="ai-blk"><strong>[${b.type}]</strong></div>`;
    }).join("");
  };

  /* ---------------- CUSTOM CONTENT BLOCKS EDITOR ---------------- */
  E.renderBlocksList = function (secId, containerId, blocks) {
    const box = document.getElementById(containerId);
    if (!box) return;
    if (!blocks || !blocks.length) {
      box.innerHTML = `<div class="hint">No custom blocks added yet. Use <strong>+ Add Block</strong> below to mix paragraphs, lists, nested questions, tables, formulas, notes, or dividers.</div>`;
      return;
    }
    box.innerHTML = "";
    blocks.forEach((blk, idx) => {
      const card = document.createElement("div");
      card.className = "section-item-card";
      card.draggable = true;
      card.ondragstart = () => { E.dragBlockIdx = idx; };
      card.ondragover = (e) => e.preventDefault();
      card.ondrop = () => {
        if (E.dragBlockIdx !== null && E.dragBlockIdx !== idx) {
          E.pushUndo();
          const [moved] = blocks.splice(E.dragBlockIdx, 1);
          blocks.splice(idx, 0, moved);
          E.dragBlockIdx = null;
          E.renderBlocksList(secId, containerId, blocks);
        }
      };

      const hdr = document.createElement("div");
      hdr.style.cssText = "display:flex; justify-content:space-between; align-items:center; margin-bottom:6px; gap:6px; flex-wrap:wrap;";
      hdr.innerHTML = `
        <span><span class="drag-handle">☰</span> <span class="badge badge-blue">${blk.type}</span></span>
        <div style="display:flex; gap:4px;">
          <button type="button" class="btn btn-sm" data-blk-save="${idx}" title="Save as reusable block">★ Save</button>
          <button type="button" class="btn btn-sm" data-blk-dup="${idx}">Dup</button>
          <button type="button" class="btn btn-sm btn-danger" data-blk-rm="${idx}">✕</button>
        </div>
      `;
      card.appendChild(hdr);

      if (blk.type === "paragraph" || blk.type === "rich_text" || blk.type === "heading" || blk.type === "note") {
        const ta = document.createElement("textarea");
        ta.rows = blk.type === "heading" ? 1 : 2;
        ta.spellcheck = true;
        ta.value = blk.text || "";
        ta.placeholder = `Enter ${blk.type} text (supports **bold**, *italic*, __underline__, $math$)...`;
        ta.oninput = (e) => { blk.text = e.target.value; };
        card.appendChild(ta);
      } else if (blk.type === "numbered_list" || blk.type === "bullet_list") {
        const ta = document.createElement("textarea");
        ta.rows = 3;
        ta.spellcheck = true;
        ta.value = (blk.items || []).join("\n");
        ta.placeholder = "One list item per line...";
        ta.oninput = (e) => { blk.items = e.target.value.split("\n").filter((x) => x.trim()); };
        card.appendChild(ta);
      } else if (blk.type === "question") {
        const qIn = document.createElement("input");
        qIn.type = "text";
        qIn.value = blk.text || "";
        qIn.placeholder = "Main question text...";
        qIn.style.marginBottom = "6px";
        qIn.oninput = (e) => { blk.text = e.target.value; };
        const subTa = document.createElement("textarea");
        subTa.rows = 2;
        subTa.value = (blk.subquestions || []).join("\n");
        subTa.placeholder = "Subquestions (one per line)...";
        subTa.oninput = (e) => { blk.subquestions = e.target.value.split("\n").filter((x) => x.trim()); };
        card.appendChild(qIn);
        card.appendChild(subTa);
      } else if (blk.type === "qa") {
        const qIn = document.createElement("input");
        qIn.type = "text";
        qIn.value = blk.question || "";
        qIn.placeholder = "Question...";
        qIn.style.marginBottom = "6px";
        qIn.oninput = (e) => { blk.question = e.target.value; };
        const aTa = document.createElement("textarea");
        aTa.rows = 2;
        aTa.value = blk.answer || "";
        aTa.placeholder = "Answer...";
        aTa.oninput = (e) => { blk.answer = e.target.value; };
        card.appendChild(qIn);
        card.appendChild(aTa);
      } else if (blk.type === "table") {
        const ta = document.createElement("textarea");
        ta.rows = 3;
        ta.value = (blk.rows || []).map((r) => r.join(" | ")).join("\n");
        ta.placeholder = "Col 1 | Col 2 | Col 3\nVal 1 | Val 2 | Val 3";
        ta.oninput = (e) => {
          blk.rows = e.target.value.split("\n").filter((x) => x.trim()).map((r) => r.split("|").map((c) => c.trim()));
          blk.has_header = blk.rows.length > 1;
        };
        card.appendChild(ta);
      } else if (blk.type === "math") {
        const inp = document.createElement("input");
        inp.type = "text";
        inp.value = blk.formula || "";
        inp.placeholder = "LaTeX formula, e.g. E = mc^2 or \\sum_{i=1}^n x_i";
        inp.oninput = (e) => { blk.formula = e.target.value; };
        card.appendChild(inp);
      } else if (blk.type === "code") {
        const ta = document.createElement("textarea");
        ta.className = "code-area";
        ta.rows = 3;
        ta.spellcheck = false;
        ta.value = blk.code || "";
        ta.placeholder = "Inline code snippet...";
        ta.oninput = (e) => { blk.code = e.target.value; };
        card.appendChild(ta);
      } else if (blk.type === "divider") {
        card.insertAdjacentHTML("beforeend", `<hr style="border:none;border-top:1px solid #94a3b8;margin:4px 0;">`);
      }

      hdr.querySelector("[data-blk-rm]").onclick = () => {
        E.pushUndo();
        blocks.splice(idx, 1);
        E.renderBlocksList(secId, containerId, blocks);
      };
      hdr.querySelector("[data-blk-dup]").onclick = () => {
        E.pushUndo();
        blocks.splice(idx + 1, 0, JSON.parse(JSON.stringify(blk)));
        E.renderBlocksList(secId, containerId, blocks);
      };
      hdr.querySelector("[data-blk-save]").onclick = async () => {
        const name = prompt("Name for reusable block:", `${blk.type} block`);
        if (!name) return;
        const data = await apiJson("/api/reusable-blocks", "POST", { name, block: blk });
        E.reusableBlocks = data.blocks || [];
        window.showStatus(`Saved reusable block "${name}".`, "success");
      };

      box.appendChild(card);
    });
  };

  E.createEmptyBlock = function (type) {
    if (type === "numbered_list" || type === "bullet_list") return { type, items: ["Item 1", "Item 2"] };
    if (type === "question") return { type, text: "", subquestions: [], keep_together: true };
    if (type === "qa") return { type, question: "", answer: "" };
    if (type === "table") return { type, rows: [["Header 1", "Header 2"], ["Value 1", "Value 2"]], has_header: true };
    if (type === "math") return { type, formula: "" };
    if (type === "code") return { type, code: "" };
    if (type === "divider") return { type };
    return { type, text: "" };
  };

  /* ---------------- FIND & REPLACE ---------------- */
  E.runFindReplace = function () {
    const findStr = document.getElementById("findInput").value;
    const repStr = document.getElementById("replaceInput").value;
    if (!findStr) return;
    E.pushUndo();
    const aimEl = document.getElementById("aimInput");
    const count = aimEl.value.split(findStr).length - 1;
    aimEl.value = aimEl.value.split(findStr).join(repStr);
    window.showStatus(`Replaced ${count} occurrence(s) in AIM.`, "info");
  };

  /* ---------------- DRAFTS & AUTO-SAVE ---------------- */
  E.saveDraftSnapshot = async function (label = "Manual Draft") {
    const exp = window.collectCurrentExperimentPayload ? window.collectCurrentExperimentPayload() : null;
    if (!exp) return;
    localStorage.setItem("record_autosave_draft", JSON.stringify(exp));
    const data = await apiJson("/api/drafts", "POST", { label, experiment: exp });
    E.drafts = data.drafts || [];
  };

  E.loadDrafts = async function () {
    try {
      const data = await apiJson("/api/drafts");
      E.drafts = data.drafts || [];
      const rb = await apiJson("/api/reusable-blocks");
      E.reusableBlocks = rb.blocks || [];
    } catch (_) {}
  };

  /* ---------------- INIT EVENT BINDINGS ---------------- */
  E.init = function () {
    const aimEl = document.getElementById("aimInput");
    if (!aimEl) return;

    // Auto-save to localStorage every 15s while editing
    setInterval(() => {
      if (window.collectCurrentExperimentPayload) {
        const exp = window.collectCurrentExperimentPayload();
        if (exp.title || exp.aim) {
          localStorage.setItem("record_autosave_draft", JSON.stringify(exp));
        }
      }
    }, 15000);

    document.getElementById("btnUndoAim").onclick = E.undo;
    document.getElementById("btnRedoAim").onclick = E.redo;
    document.getElementById("btnBoldAim").onclick = () => E.wrapSelection("aimInput", "**", "**");
    document.getElementById("btnItalicAim").onclick = () => E.wrapSelection("aimInput", "*", "*");
    document.getElementById("btnUnderAim").onclick = () => E.wrapSelection("aimInput", "__", "__");
    document.getElementById("btnMathAim").onclick = () => E.wrapSelection("aimInput", "$", "$");

    document.getElementById("btnToggleFindReplace").onclick = () => {
      const bar = document.getElementById("findReplaceBar");
      bar.style.display = bar.style.display === "none" ? "flex" : "none";
    };
    document.getElementById("btnDoReplace").onclick = E.runFindReplace;

    document.getElementById("aimFormatSelect").onchange = (e) => {
      const mode = e.target.value;
      const customWrap = document.getElementById("aimCustomBlocksWrap");
      if (mode === "custom") {
        customWrap.style.display = "block";
        if (!E.aimBlocks.length && aimEl.value.trim()) {
          E.aimBlocks = [{ type: "paragraph", text: aimEl.value.trim() }];
        }
        E.renderBlocksList("aim", "aimBlocksContainer", E.aimBlocks);
      } else {
        customWrap.style.display = "none";
        if (aimEl.value.trim()) {
          E.pushUndo();
          aimEl.value = E.applyQuestionFormat(aimEl.value, mode);
        }
      }
    };

    document.getElementById("btnAddAimBlock").onclick = () => {
      const type = document.getElementById("addAimBlockType").value;
      E.pushUndo();
      E.aimBlocks.push(E.createEmptyBlock(type));
      document.getElementById("aimCustomBlocksWrap").style.display = "block";
      document.getElementById("aimFormatSelect").value = "custom";
      E.renderBlocksList("aim", "aimBlocksContainer", E.aimBlocks);
    };

    document.getElementById("btnInsertReusable").onclick = async () => {
      await E.loadDrafts();
      if (!E.reusableBlocks.length) {
        window.showStatus("No reusable blocks saved yet. Click ★ Save on any content block to save one.", "info");
        return;
      }
      const names = E.reusableBlocks.map((b, i) => `${i + 1}. ${b.name} (${b.block.type})`).join("\n");
      const choice = prompt(`Choose block number to insert:\n${names}`, "1");
      const idx = parseInt(choice, 10) - 1;
      if (idx >= 0 && idx < E.reusableBlocks.length) {
        E.pushUndo();
        E.aimBlocks.push(JSON.parse(JSON.stringify(E.reusableBlocks[idx].block)));
        document.getElementById("aimCustomBlocksWrap").style.display = "block";
        document.getElementById("aimFormatSelect").value = "custom";
        E.renderBlocksList("aim", "aimBlocksContainer", E.aimBlocks);
      }
    };

    document.getElementById("btnUploadExtract").onclick = () => document.getElementById("extractFileInput").click();
    document.getElementById("extractFileInput").onchange = (e) => {
      if (e.target.files[0]) E.uploadForExtraction(e.target.files[0]);
      e.target.value = "";
    };

    document.getElementById("btnAnalyzeAim").onclick = () => {
      E.analyzeAimText().catch((err) => window.showStatus(err.message, "error"));
    };

    document.getElementById("btnExtractInsertText").onclick = () => {
      E.pushUndo();
      aimEl.value = document.getElementById("extractPreviewText").value;
      document.getElementById("extractModal").style.display = "none";
    };
    document.getElementById("btnExtractInsertBlocks").onclick = () => {
      E.pushUndo();
      aimEl.value = document.getElementById("extractPreviewText").value;
      E.aimBlocks = (E.pendingExtract && E.pendingExtract.blocks) ? JSON.parse(JSON.stringify(E.pendingExtract.blocks)) : [];
      document.getElementById("aimFormatSelect").value = "custom";
      document.getElementById("aimCustomBlocksWrap").style.display = "block";
      E.renderBlocksList("aim", "aimBlocksContainer", E.aimBlocks);
      document.getElementById("extractModal").style.display = "none";
    };
    document.getElementById("btnExtractCancel").onclick = () => {
      document.getElementById("extractModal").style.display = "none";
    };

    document.getElementById("btnAiApprove").onclick = () => {
      if (!E.pendingSuggestion) return;
      E.pushUndo();
      E.aimBlocks = JSON.parse(JSON.stringify(E.pendingSuggestion.suggested_blocks || []));
      document.getElementById("aimFormatSelect").value = "custom";
      document.getElementById("aimCustomBlocksWrap").style.display = "block";
      E.renderBlocksList("aim", "aimBlocksContainer", E.aimBlocks);
      document.getElementById("aiModal").style.display = "none";
      window.showStatus("Suggested structure applied!", "success");
    };
    document.getElementById("btnAiKeepOriginal").onclick = () => {
      document.getElementById("aiModal").style.display = "none";
    };

    document.getElementById("btnSaveDraft").onclick = async () => {
      const label = prompt("Draft label:", `Draft ${new Date().toLocaleTimeString()}`) || "Draft";
      await E.saveDraftSnapshot(label);
      window.showStatus("Draft snapshot saved!", "success");
    };
    document.getElementById("btnRestoreDraft").onclick = async () => {
      await E.loadDrafts();
      if (!E.drafts.length) {
        const local = localStorage.getItem("record_autosave_draft");
        if (local && confirm("Restore latest browser auto-saved draft?")) {
          window.populateFormFromObject(JSON.parse(local));
        } else {
          window.showStatus("No saved drafts found.", "info");
        }
        return;
      }
      const list = E.drafts.slice(0, 10).map((d, i) => `${i + 1}. ${d.label} (${d.timestamp})`).join("\n");
      const pick = prompt(`Choose draft number to restore:\n${list}`, "1");
      const idx = parseInt(pick, 10) - 1;
      if (idx >= 0 && idx < E.drafts.length && window.populateFormFromObject) {
        window.populateFormFromObject(E.drafts[idx].experiment);
        window.showStatus("Draft restored!", "success");
      }
    };

    E.loadDrafts();
  };
})();
