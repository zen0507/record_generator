/* Document Settings, Presets, Live Preview, and Dynamic Experiment Form Helpers */

(function () {
  window.RecordSettings = {
    config: null,
    presets: [],
    headingTemplates: [],
    activePresetId: "original",
    activeTab: "presets",
    dragSrcIdx: null,
  };

  const S = window.RecordSettings;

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

  function deepClone(obj) {
    return JSON.parse(JSON.stringify(obj));
  }

  function applyCap(text, mode) {
    if (!text) return "";
    if (mode === "upper") return text.toUpperCase();
    if (mode === "lower") return text.toLowerCase();
    if (mode === "title") return text.replace(/\b\w/g, (c) => c.toUpperCase());
    return text;
  }

  function formatRoman(num, lower = false) {
    const map = [
      [1000, "M"], [900, "CM"], [500, "D"], [400, "CD"],
      [100, "C"], [90, "XC"], [50, "L"], [40, "XL"],
      [10, "X"], [9, "IX"], [5, "V"], [4, "IV"], [1, "I"],
    ];
    let n = Math.max(1, num);
    let out = "";
    for (const [v, sym] of map) {
      while (n >= v) {
        out += sym;
        n -= v;
      }
    }
    return lower ? out.toLowerCase() : out;
  }

  function formatPreviewPageNum(n, pn) {
    const style = pn.style || "arabic";
    let s = String(n);
    if (style === "roman") s = formatRoman(n, false);
    else if (style === "roman_lower") s = formatRoman(n, true);
    return `${pn.prefix || ""}${s}${pn.suffix || ""}`;
  }

  function formatExpNumberPreview(cycle, expNum, cfg) {
    const num = cfg.numbering || {};
    let nStr = String(expNum);
    const pad = parseInt(num.zero_pad || 0, 10);
    if (pad > 0) nStr = nStr.padStart(pad, "0");
    if (num.include_cycle_in_number) {
      nStr = `${cycle}${num.cycle_separator || "."}${nStr}`;
    }
    return `${num.prefix || ""}${nStr}`;
  }

  S.loadSettings = async function () {
    const data = await apiJson("/api/settings");
    S.config = data.config;
    S.presets = data.presets || [];
    S.headingTemplates = data.heading_templates || [];
    S.activePresetId = data.active_preset_id || "original";
    S.renderAll();
    S.syncExperimentFormExtras();
  };

  S.saveSettings = async function (silent = false) {
    if (!S.config) return;
    const data = await apiJson("/api/settings", "POST", { config: S.config });
    S.config = data.config;
    S.syncExperimentFormExtras();
    if (!silent && window.showStatus) {
      window.showStatus("Document settings saved! Generate PDF to apply to output.", "success");
    }
  };

  S.renderAll = function () {
    if (!S.config) return;
    S.renderPresetsTab();
    S.renderHeadingsTab();
    S.renderNumberingTab();
    S.renderPageNumberingTab();
    S.renderArrangementTab();
    S.renderDesignTab();
    S.renderLivePreview();
    S.refreshNumberingPlanPreview();
  };

  /* ---------------- TAB 1: PRESETS ---------------- */
  S.renderPresetsTab = function () {
    const dashSum = document.getElementById("dashPresetsSummary");
    if (dashSum) {
      const act = S.presets.find((x) => x.id === S.activePresetId);
      dashSum.innerHTML = `<strong>Active Template:</strong> ${act ? act.name : "Original"}<div class="hint">${S.presets.length} template(s) available</div>`;
    }
    const el = document.getElementById("tab-presets");
    if (!el) return;
    el.innerHTML = `
      <div class="settings-actions-row">
        <button type="button" class="btn btn-primary btn-sm" id="btnSaveAsPreset">+ Save Current as New Preset</button>
        <button type="button" class="btn btn-sm" id="btnImportPreset">Import JSON</button>
        <input type="file" id="importPresetFile" accept=".json,application/json" style="display:none;" />
        <button type="button" class="btn btn-sm btn-danger" id="btnResetOriginal">Restore Original Settings</button>
      </div>
      <div class="preset-grid">
        ${S.presets.map((p) => {
          const active = p.id === S.activePresetId;
          return `
            <div class="preset-card ${active ? "active" : ""}">
              <div class="preset-card-hdr">
                <strong>${p.name}</strong>
                <span class="badge ${p.builtin ? "badge-muted" : "badge-blue"}">${p.builtin ? "Built-in" : "Custom"}</span>
              </div>
              <p class="hint" style="margin:6px 0 10px;">${p.description || "Custom configuration profile."}</p>
              <div class="preset-card-btns">
                <button type="button" class="btn btn-sm ${active ? "btn-success" : "btn-primary"}" data-apply="${p.id}">
                  ${active ? "Active (Re-Apply)" : "Apply"}
                </button>
                <button type="button" class="btn btn-sm" data-dup="${p.id}">Duplicate</button>
                <button type="button" class="btn btn-sm" data-exp="${p.id}">Export</button>
                ${!p.builtin ? `<button type="button" class="btn btn-sm" data-ren="${p.id}">Rename</button>` : ""}
                ${!p.builtin ? `<button type="button" class="btn btn-sm btn-danger" data-del="${p.id}">Delete</button>` : ""}
              </div>
            </div>
          `;
        }).join("")}
      </div>
    `;

    el.querySelectorAll("[data-apply]").forEach((btn) => {
      btn.onclick = async () => {
        const id = btn.getAttribute("data-apply");
        const data = await apiJson(`/api/presets/${id}/apply`, "POST");
        S.config = data.config;
        S.activePresetId = data.active_preset_id;
        S.renderAll();
        S.syncExperimentFormExtras();
        window.showStatus("Preset applied!", "success");
      };
    });

    el.querySelectorAll("[data-dup]").forEach((btn) => {
      btn.onclick = async () => {
        const id = btn.getAttribute("data-dup");
        const src = S.presets.find((x) => x.id === id);
        const name = prompt("Name for duplicated preset:", `${src.name} (Copy)`);
        if (!name) return;
        const data = await apiJson("/api/presets", "POST", {
          name,
          description: src.description || "",
          config: src.config,
        });
        S.presets = data.presets;
        S.activePresetId = data.active_preset_id;
        S.renderPresetsTab();
        window.showStatus("Preset duplicated!", "success");
      };
    });

    el.querySelectorAll("[data-ren]").forEach((btn) => {
      btn.onclick = async () => {
        const id = btn.getAttribute("data-ren");
        const src = S.presets.find((x) => x.id === id);
        const name = prompt("New preset name:", src.name);
        if (!name) return;
        const data = await apiJson(`/api/presets/${id}`, "PUT", { name });
        S.presets = data.presets;
        S.renderPresetsTab();
      };
    });

    el.querySelectorAll("[data-del]").forEach((btn) => {
      btn.onclick = async () => {
        const id = btn.getAttribute("data-del");
        if (!confirm("Delete this custom preset?")) return;
        const data = await apiJson(`/api/presets/${id}`, "DELETE");
        S.presets = data.presets;
        S.activePresetId = data.active_preset_id;
        S.renderPresetsTab();
      };
    });

    el.querySelectorAll("[data-exp]").forEach((btn) => {
      btn.onclick = () => {
        const id = btn.getAttribute("data-exp");
        const src = S.presets.find((x) => x.id === id);
        const blob = new Blob([JSON.stringify(src, null, 2)], { type: "application/json" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `${src.id}_preset.json`;
        a.click();
      };
    });

    document.getElementById("btnSaveAsPreset").onclick = async () => {
      const name = prompt("Enter a name for your custom preset:", "My Record Style");
      if (!name) return;
      const desc = prompt("Optional short description:", "Custom practical record settings") || "";
      const data = await apiJson("/api/presets", "POST", { name, description: desc, config: S.config });
      S.presets = data.presets;
      S.activePresetId = data.active_preset_id;
      S.renderPresetsTab();
      window.showStatus(`Saved preset "${name}".`, "success");
    };

    document.getElementById("btnImportPreset").onclick = () => document.getElementById("importPresetFile").click();
    document.getElementById("importPresetFile").onchange = async (e) => {
      const f = e.target.files[0];
      if (!f) return;
      try {
        const parsed = JSON.parse(await f.text());
        const data = await apiJson("/api/presets/import", "POST", parsed);
        S.presets = data.presets;
        S.config = data.config;
        S.activePresetId = data.active_preset_id;
        S.renderAll();
        S.syncExperimentFormExtras();
        window.showStatus("Template imported and applied!", "success");
      } catch (err) {
        window.showStatus("Invalid JSON template: " + err.message, "error");
      }
      e.target.value = "";
    };

    document.getElementById("btnResetOriginal").onclick = async () => {
      if (!confirm("Restore all settings to the Original Uploaded Document Style?")) return;
      const data = await apiJson("/api/settings/reset", "POST");
      S.config = data.config;
      S.activePresetId = data.active_preset_id;
      S.renderAll();
      S.syncExperimentFormExtras();
      window.showStatus("Restored original document settings.", "success");
    };
  };

  /* ---------------- TAB 2: HEADINGS & SECTIONS ---------------- */
  S.renderHeadingsTab = function () {
    const el = document.getElementById("tab-headings");
    if (!el) return;
    const h = S.config.headings;
    const sections = h.sections || [];

    el.innerHTML = `
      <div class="sub-card">
        <h3>Document Labels</h3>
        <div class="grid-2">
          <div><label>Cycle Divider Label</label><input type="text" id="hCycleLabel" value="${h.cycle_label || "CYCLE"}" /></div>
          <div><label>Cycle Meta Label</label><input type="text" id="hCycleMetaLabel" value="${h.cycle_meta_label || "Lab Cycle"}" /></div>
          <div><label>Date Label</label><input type="text" id="hDateLabel" value="${h.date_label || "Date"}" /></div>
          <div><label>Output Page Heading</label><input type="text" id="hOutputHeading" value="${h.output_heading || "OUTPUT:"}" /></div>
        </div>
      </div>

      <div class="sub-card">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:10px;">
          <h3 style="margin:0;">Section Headings (Drag to Reorder)</h3>
          <div style="display:flex; gap:6px; flex-wrap:wrap;">
            <select id="addSectionPresetSelect" style="width:auto;">
              <option value="aim|AIM:">AIM:</option>
              <option value="objective|OBJECTIVE:">OBJECTIVE:</option>
              <option value="theory|THEORY:">THEORY:</option>
              <option value="requirements|REQUIREMENTS:">REQUIREMENTS:</option>
              <option value="algorithm|ALGORITHM:">ALGORITHM:</option>
              <option value="procedure|PROCEDURE:">PROCEDURE:</option>
              <option value="program|PROGRAM:">PROGRAM:</option>
              <option value="result|RESULT:">RESULT:</option>
              <option value="conclusion|CONCLUSION:">CONCLUSION:</option>
              <option value="notes|NOTES:">NOTES:</option>
              <option value="custom|CUSTOM SECTION:">Custom Heading...</option>
            </select>
            <button type="button" class="btn btn-sm btn-primary" id="btnAddSection">+ Add Heading</button>
          </div>
        </div>
        <div id="sectionsReorderList">
          ${sections.map((sec, idx) => `
            <div class="section-item-card" draggable="true" data-sec-idx="${idx}">
              <div class="section-item-top">
                <span class="drag-handle" title="Drag to reorder">☰</span>
                <input type="checkbox" data-sec-toggle="${idx}" ${sec.enabled ? "checked" : ""} title="Show/Hide section (keeps content)" />
                <input type="text" data-sec-label="${idx}" value="${sec.label || ""}" style="max-width:170px; font-weight:600;" />
                <select data-sec-cap="${idx}" style="max-width:110px;">
                  <option value="upper" ${sec.capitalization === "upper" ? "selected" : ""}>UPPERCASE</option>
                  <option value="title" ${sec.capitalization === "title" ? "selected" : ""}>Title Case</option>
                  <option value="lower" ${sec.capitalization === "lower" ? "selected" : ""}>lowercase</option>
                  <option value="as_is" ${sec.capitalization === "as_is" ? "selected" : ""}>As Typed</option>
                </select>
                <select data-sec-align="${idx}" style="max-width:95px;">
                  <option value="left" ${sec.alignment === "left" ? "selected" : ""}>Left</option>
                  <option value="center" ${sec.alignment === "center" ? "selected" : ""}>Center</option>
                  <option value="right" ${sec.alignment === "right" ? "selected" : ""}>Right</option>
                </select>
                <input type="number" data-sec-size="${idx}" value="${sec.size_pt || 14}" min="8" max="28" style="max-width:60px;" title="Heading font size (pt)" />
                <button type="button" class="btn btn-sm" data-sec-adv="${idx}" title="Detailed spacing & numbering">Spacing</button>
                <button type="button" class="btn btn-sm" data-sec-dup="${idx}" title="Duplicate section">Dup</button>
                <button type="button" class="btn btn-sm" data-sec-up="${idx}" ${idx === 0 ? "disabled" : ""}>↑</button>
                <button type="button" class="btn btn-sm" data-sec-dn="${idx}" ${idx === sections.length - 1 ? "disabled" : ""}>↓</button>
                <button type="button" class="btn btn-sm btn-danger" data-sec-rm="${idx}" title="Delete section">✕</button>
              </div>
              <div class="sec-adv-drawer" id="secAdv_${idx}" style="display:none; margin-top:8px; padding-top:8px; border-top:1px dashed #cbd5e1;">
                <div class="grid-3">
                  <div><label>Space Before (pt)</label><input type="number" data-sec-sb="${idx}" value="${sec.space_before_pt ?? 0}" /></div>
                  <div><label>Space After (pt)</label><input type="number" data-sec-sa="${idx}" value="${sec.space_after_pt ?? 2}" /></div>
                  <div><label>Indent (in)</label><input type="number" step="0.1" data-sec-ind="${idx}" value="${sec.indent_in ?? 0.5}" /></div>
                  <div><label>First-Line Indent (in)</label><input type="number" step="0.1" data-sec-fli="${idx}" value="${sec.first_line_indent_in ?? 0}" /></div>
                  <div><label>Paragraph Spacing (pt)</label><input type="number" data-sec-ps="${idx}" value="${sec.paragraph_spacing_pt ?? 3}" /></div>
                  <div><label>List Item Spacing (pt)</label><input type="number" data-sec-ls="${idx}" value="${sec.list_item_spacing_pt ?? 3}" /></div>
                  <div>
                    <label>List Numbering</label>
                    <select data-sec-numstyle="${idx}">
                      <option value="1" ${(sec.list_number_style || "1") === "1" ? "selected" : ""}>1, 2, 3</option>
                      <option value="01" ${sec.list_number_style === "01" ? "selected" : ""}>01, 02, 03</option>
                      <option value="(1)" ${sec.list_number_style === "(1)" ? "selected" : ""}>(1), (2), (3)</option>
                      <option value="(a)" ${sec.list_number_style === "(a)" ? "selected" : ""}>(a), (b), (c)</option>
                      <option value="A" ${sec.list_number_style === "A" ? "selected" : ""}>A, B, C</option>
                      <option value="(i)" ${sec.list_number_style === "(i)" ? "selected" : ""}>(i), (ii), (iii)</option>
                      <option value="I" ${sec.list_number_style === "I" ? "selected" : ""}>I, II, III</option>
                      <option value="custom" ${sec.list_number_style === "custom" ? "selected" : ""}>Custom Symbol</option>
                    </select>
                  </div>
                  <div style="display:flex; align-items:end; gap:10px;">
                    <label class="toggle-row"><input type="checkbox" data-sec-pb="${idx}" ${sec.page_break_before ? "checked" : ""} /> Start on New Page</label>
                    ${sec.id === "result" ? `<label class="toggle-row"><input type="checkbox" data-sec-pin="${idx}" ${sec.pin_bottom ? "checked" : ""} /> Pin bottom</label>` : ""}
                  </div>
                </div>
              </div>
            </div>
          `).join("")}
        </div>
        <div id="deletedSectionsTray" style="margin-top:8px;">
          ${(window.ContentEditor && window.ContentEditor.deletedSectionsTrash.length) ? `
            <span class="hint">Deleted sections (click to restore): </span>
            ${window.ContentEditor.deletedSectionsTrash.map((d, ti) => `<button type="button" class="btn btn-sm" data-sec-restore="${ti}">↺ ${d.label}</button>`).join(" ")}
          ` : ""}
        </div>
      </div>

      <div class="sub-card">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
          <h3 style="margin:0;">Heading Templates</h3>
          <button type="button" class="btn btn-sm" id="btnSaveHeadingTpl">Save Headings as Template</button>
        </div>
        <div class="hint" style="margin-top:6px;">
          ${S.headingTemplates.length ? S.headingTemplates.map((t) => `
            <span class="tpl-pill">
              <button type="button" class="btn btn-sm" data-apply-htpl="${t.id}">${t.name}</button>
              <button type="button" class="btn btn-sm btn-danger" data-del-htpl="${t.id}">✕</button>
            </span>
          `).join(" ") : "No saved heading templates yet."}
        </div>
      </div>
    `;

    const bindInput = (id, fn) => {
      document.getElementById(id).oninput = (e) => {
        fn(e.target.value);
        S.renderLivePreview();
      };
    };
    bindInput("hCycleLabel", (v) => { h.cycle_label = v; });
    bindInput("hCycleMetaLabel", (v) => { h.cycle_meta_label = v; });
    bindInput("hDateLabel", (v) => { h.date_label = v; });
    bindInput("hOutputHeading", (v) => { h.output_heading = v; });

    document.getElementById("btnAddSection").onclick = () => {
      const val = document.getElementById("addSectionPresetSelect").value;
      const [rawId, rawLabel] = val.split("|");
      let label = rawLabel;
      let id = rawId;
      if (rawId === "custom") {
        const customName = prompt("Enter custom heading name (e.g., ALGORITHM, VIVA QUESTIONS):");
        if (!customName) return;
        label = customName.trim();
        id = "custom_" + label.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");
      }
      if (sections.some((s) => s.id === id)) {
        id = id + "_" + Date.now().toString().slice(-4);
      }
      sections.push({
        id,
        label,
        enabled: true,
        capitalization: "upper",
        font: "",
        size_pt: 14,
        weight: "bold",
        alignment: "left",
        space_before_pt: 6,
        space_after_pt: 2,
        pin_bottom: false,
        indent_in: 0.5,
        is_custom: true,
      });
      S.renderHeadingsTab();
      S.renderLivePreview();
      S.syncExperimentFormExtras();
    };

    el.querySelectorAll("[data-sec-toggle]").forEach((cb) => {
      cb.onchange = (e) => {
        sections[+e.target.dataset.secToggle].enabled = e.target.checked;
        S.renderLivePreview();
        S.syncExperimentFormExtras();
      };
    });
    el.querySelectorAll("[data-sec-label]").forEach((inp) => {
      inp.oninput = (e) => {
        sections[+e.target.dataset.secLabel].label = e.target.value;
        S.renderLivePreview();
        S.syncExperimentFormExtras();
      };
    });
    el.querySelectorAll("[data-sec-cap]").forEach((sel) => {
      sel.onchange = (e) => {
        sections[+e.target.dataset.secCap].capitalization = e.target.value;
        S.renderLivePreview();
      };
    });
    el.querySelectorAll("[data-sec-align]").forEach((sel) => {
      sel.onchange = (e) => {
        sections[+e.target.dataset.secAlign].alignment = e.target.value;
        S.renderLivePreview();
      };
    });
    el.querySelectorAll("[data-sec-size]").forEach((inp) => {
      inp.oninput = (e) => {
        sections[+e.target.dataset.secSize].size_pt = parseFloat(e.target.value) || 14;
        S.renderLivePreview();
      };
    });
    el.querySelectorAll("[data-sec-adv]").forEach((btn) => {
      btn.onclick = () => {
        const d = document.getElementById("secAdv_" + btn.dataset.secAdv);
        if (d) d.style.display = d.style.display === "none" ? "block" : "none";
      };
    });
    el.querySelectorAll("[data-sec-dup]").forEach((btn) => {
      btn.onclick = () => {
        const i = +btn.dataset.secDup;
        const copy = deepClone(sections[i]);
        copy.id = copy.id + "_copy_" + Date.now().toString().slice(-4);
        copy.label = copy.label + " (Copy)";
        copy.is_custom = true;
        sections.splice(i + 1, 0, copy);
        S.renderHeadingsTab();
        S.renderLivePreview();
        S.syncExperimentFormExtras();
      };
    });
    el.querySelectorAll("[data-sec-sb]").forEach((inp) => {
      inp.oninput = (e) => { sections[+e.target.dataset.secSb].space_before_pt = parseFloat(e.target.value) || 0; };
    });
    el.querySelectorAll("[data-sec-sa]").forEach((inp) => {
      inp.oninput = (e) => { sections[+e.target.dataset.secSa].space_after_pt = parseFloat(e.target.value) || 0; };
    });
    el.querySelectorAll("[data-sec-ind]").forEach((inp) => {
      inp.oninput = (e) => { sections[+e.target.dataset.secInd].indent_in = parseFloat(e.target.value) || 0; };
    });
    el.querySelectorAll("[data-sec-fli]").forEach((inp) => {
      inp.oninput = (e) => { sections[+e.target.dataset.secFli].first_line_indent_in = parseFloat(e.target.value) || 0; };
    });
    el.querySelectorAll("[data-sec-ps]").forEach((inp) => {
      inp.oninput = (e) => { sections[+e.target.dataset.secPs].paragraph_spacing_pt = parseFloat(e.target.value) || 0; };
    });
    el.querySelectorAll("[data-sec-ls]").forEach((inp) => {
      inp.oninput = (e) => { sections[+e.target.dataset.secLs].list_item_spacing_pt = parseFloat(e.target.value) || 0; };
    });
    el.querySelectorAll("[data-sec-numstyle]").forEach((sel) => {
      sel.onchange = (e) => { sections[+e.target.dataset.secNumstyle].list_number_style = e.target.value; };
    });
    el.querySelectorAll("[data-sec-pb]").forEach((cb) => {
      cb.onchange = (e) => { sections[+e.target.dataset.secPb].page_break_before = e.target.checked; };
    });
    el.querySelectorAll("[data-sec-pin]").forEach((cb) => {
      cb.onchange = (e) => {
        sections[+e.target.dataset.secPin].pin_bottom = e.target.checked;
        S.renderLivePreview();
      };
    });
    el.querySelectorAll("[data-sec-up]").forEach((btn) => {
      btn.onclick = () => {
        const i = +btn.dataset.secUp;
        if (i > 0) {
          [sections[i - 1], sections[i]] = [sections[i], sections[i - 1]];
          S.renderHeadingsTab();
          S.renderLivePreview();
        }
      };
    });
    el.querySelectorAll("[data-sec-dn]").forEach((btn) => {
      btn.onclick = () => {
        const i = +btn.dataset.secDn;
        if (i < sections.length - 1) {
          [sections[i], sections[i + 1]] = [sections[i + 1], sections[i]];
          S.renderHeadingsTab();
          S.renderLivePreview();
        }
      };
    });
    el.querySelectorAll("[data-sec-rm]").forEach((btn) => {
      btn.onclick = () => {
        const i = +btn.dataset.secRm;
        if (!confirm(`Delete section "${sections[i].label}"? You can restore it from the tray below.`)) return;
        const [removed] = sections.splice(i, 1);
        if (window.ContentEditor) window.ContentEditor.deletedSectionsTrash.push(removed);
        S.renderHeadingsTab();
        S.renderLivePreview();
        S.syncExperimentFormExtras();
      };
    });
    el.querySelectorAll("[data-sec-restore]").forEach((btn) => {
      btn.onclick = () => {
        const ti = +btn.dataset.secRestore;
        if (window.ContentEditor) {
          const [restored] = window.ContentEditor.deletedSectionsTrash.splice(ti, 1);
          if (restored) sections.push(restored);
          S.renderHeadingsTab();
          S.renderLivePreview();
          S.syncExperimentFormExtras();
        }
      };
    });

    // Drag and drop
    el.querySelectorAll(".section-item-card").forEach((card) => {
      card.ondragstart = () => { S.dragSrcIdx = +card.dataset.secIdx; };
      card.ondragover = (e) => e.preventDefault();
      card.ondrop = () => {
        const targetIdx = +card.dataset.secIdx;
        if (S.dragSrcIdx !== null && S.dragSrcIdx !== targetIdx) {
          const [moved] = sections.splice(S.dragSrcIdx, 1);
          sections.splice(targetIdx, 0, moved);
          S.dragSrcIdx = null;
          S.renderHeadingsTab();
          S.renderLivePreview();
        }
      };
    });

    document.getElementById("btnSaveHeadingTpl").onclick = async () => {
      const name = prompt("Name for this heading template:", "Standard Headings");
      if (!name) return;
      const data = await apiJson("/api/heading-templates", "POST", { name, headings: S.config.headings });
      S.headingTemplates = data.heading_templates;
      S.renderHeadingsTab();
      window.showStatus("Heading template saved!", "success");
    };
    el.querySelectorAll("[data-apply-htpl]").forEach((btn) => {
      btn.onclick = () => {
        const tpl = S.headingTemplates.find((t) => t.id === btn.dataset.applyHtpl);
        if (tpl) {
          S.config.headings = deepClone(tpl.headings);
          S.renderHeadingsTab();
          S.renderLivePreview();
          S.syncExperimentFormExtras();
        }
      };
    });
    el.querySelectorAll("[data-del-htpl]").forEach((btn) => {
      btn.onclick = async () => {
        const data = await apiJson(`/api/heading-templates/${btn.dataset.delHtpl}`, "DELETE");
        S.headingTemplates = data.heading_templates;
        S.renderHeadingsTab();
      };
    });
  };

  /* ---------------- TAB 3: PROGRAM & CYCLE NUMBERING ---------------- */
  S.renderNumberingTab = function () {
    const el = document.getElementById("tab-numbering");
    if (!el) return;
    const n = S.config.numbering;
    const cl = S.config.cycle_layout;
    const presetLabels = ["Experiment", "Experiment No.", "Program No.", "Practical No."];
    const isCustomLbl = !presetLabels.includes(n.label);

    el.innerHTML = `
      <div class="sub-card">
        <h3>Program / Experiment Identification</h3>
        <div class="grid-2">
          <div>
            <label>Identification Label</label>
            <select id="numLabelSelect">
              ${presetLabels.map((l) => `<option value="${l}" ${n.label === l ? "selected" : ""}>${l}</option>`).join("")}
              <option value="__custom__" ${isCustomLbl ? "selected" : ""}>Custom Label...</option>
            </select>
          </div>
          <div>
            <label>Custom Label Text</label>
            <input type="text" id="numLabelText" value="${n.label || "Experiment"}" />
          </div>
          <div>
            <label>Numbering Mode</label>
            <select id="numMode">
              <option value="manual" ${n.mode === "manual" ? "selected" : ""}>Manual (use Exp. No entered per experiment)</option>
              <option value="auto" ${n.mode === "auto" ? "selected" : ""}>Automatic sequential numbering</option>
            </select>
          </div>
          <div>
            <label>Numbering Scope</label>
            <select id="numScope">
              <option value="continuous" ${n.scope === "continuous" ? "selected" : ""}>Continuous across all cycles</option>
              <option value="per_cycle" ${n.scope === "per_cycle" ? "selected" : ""}>Restart numbering for each cycle</option>
            </select>
          </div>
          <div>
            <label>Number Prefix (e.g. EXP- or PRG-)</label>
            <input type="text" id="numPrefix" value="${n.prefix || ""}" placeholder="Optional prefix" />
          </div>
          <div>
            <label>Zero Padding</label>
            <select id="numZeroPad">
              <option value="0" ${!n.zero_pad ? "selected" : ""}>None (1, 2, 3)</option>
              <option value="2" ${n.zero_pad === 2 ? "selected" : ""}>2 digits (01, 02, 03)</option>
              <option value="3" ${n.zero_pad === 3 ? "selected" : ""}>3 digits (001, 002, 003)</option>
            </select>
          </div>
        </div>
        <div class="toggle-grid" style="margin-top:10px;">
          <label class="toggle-row"><input type="checkbox" id="numIncludeCycle" ${n.include_cycle_in_number ? "checked" : ""} /> Include cycle number in program number (e.g. 1.01)</label>
          <label class="toggle-row"><input type="checkbox" id="numShowMeta" ${n.show_meta_line !== false ? "checked" : ""} /> Show identification line above title</label>
          <label class="toggle-row"><input type="checkbox" id="numTitleWithNum" ${n.title_with_number ? "checked" : ""} /> Also prefix number to Experiment Title</label>
        </div>
      </div>

      <div class="sub-card">
        <h3>Cycle & Divider Page Options</h3>
        <div class="toggle-grid">
          <label class="toggle-row"><input type="checkbox" id="clIncludePages" ${cl.include_cycle_pages ? "checked" : ""} /> Include cycle divider pages</label>
          <label class="toggle-row"><input type="checkbox" id="clShowEveryPage" ${cl.show_cycle_on_every_page !== false ? "checked" : ""} /> Display cycle heading on every program page</label>
          <label class="toggle-row"><input type="checkbox" id="clUppercase" ${cl.divider_uppercase !== false ? "checked" : ""} /> Uppercase cycle divider heading</label>
        </div>
        <div class="grid-2" style="margin-top:10px;">
          <div>
            <label>Divider Page Style</label>
            <select id="clDividerStyle">
              <option value="centered_bold" ${cl.divider_style === "centered_bold" ? "selected" : ""}>Centered Bold (Original)</option>
              <option value="boxed" ${cl.divider_style === "boxed" ? "selected" : ""}>Boxed Frame</option>
              <option value="minimal_top" ${cl.divider_style === "minimal_top" ? "selected" : ""}>Minimal Top</option>
            </select>
          </div>
          <div>
            <label>Divider Subtitle (Optional)</label>
            <input type="text" id="clDividerSubtitle" value="${cl.divider_subtitle || ""}" placeholder="e.g., Web Programming Lab" />
          </div>
        </div>
      </div>
    `;

    document.getElementById("numLabelSelect").onchange = (e) => {
      if (e.target.value !== "__custom__") {
        n.label = e.target.value;
        document.getElementById("numLabelText").value = n.label;
        S.renderLivePreview();
      }
    };
    document.getElementById("numLabelText").oninput = (e) => {
      n.label = e.target.value;
      S.renderLivePreview();
    };
    document.getElementById("numMode").onchange = (e) => { n.mode = e.target.value; S.refreshNumberingPlanPreview(); };
    document.getElementById("numScope").onchange = (e) => { n.scope = e.target.value; S.refreshNumberingPlanPreview(); };
    document.getElementById("numPrefix").oninput = (e) => { n.prefix = e.target.value; S.renderLivePreview(); };
    document.getElementById("numZeroPad").onchange = (e) => { n.zero_pad = parseInt(e.target.value, 10); S.renderLivePreview(); };
    document.getElementById("numIncludeCycle").onchange = (e) => { n.include_cycle_in_number = e.target.checked; S.renderLivePreview(); };
    document.getElementById("numShowMeta").onchange = (e) => { n.show_meta_line = e.target.checked; S.renderLivePreview(); };
    document.getElementById("numTitleWithNum").onchange = (e) => { n.title_with_number = e.target.checked; S.renderLivePreview(); };

    document.getElementById("clIncludePages").onchange = (e) => {
      cl.include_cycle_pages = e.target.checked;
      S.config.layout.include_cycle_pages = e.target.checked;
      S.renderLivePreview();
      S.refreshNumberingPlanPreview();
    };
    document.getElementById("clShowEveryPage").onchange = (e) => {
      cl.show_cycle_on_every_page = e.target.checked;
      n.show_cycle_on_meta = e.target.checked;
      S.renderLivePreview();
    };
    document.getElementById("clUppercase").onchange = (e) => { cl.divider_uppercase = e.target.checked; S.renderLivePreview(); };
    document.getElementById("clDividerStyle").onchange = (e) => { cl.divider_style = e.target.value; S.renderLivePreview(); };
    document.getElementById("clDividerSubtitle").oninput = (e) => { cl.divider_subtitle = e.target.value; S.renderLivePreview(); };
  };

  /* ---------------- TAB 4: ADVANCED PAGE NUMBERING ---------------- */
  S.renderPageNumberingTab = function () {
    const el = document.getElementById("tab-page-numbering");
    if (!el) return;
    const pn = S.config.page_numbering;
    const cp = pn.custom_pages || {};

    el.innerHTML = `
      <div class="sub-card">
        <h3>A. Starting Page &amp; Displayed Number</h3>
        <p class="hint" style="margin:0 0 10px;">Choose which physical PDF page starts numbering (pages before it stay unnumbered) and what number is printed on that page.</p>
        <div class="grid-2">
          <div>
            <label>Start page numbering from (Physical PDF Page)</label>
            <input type="number" id="pnStartPhys" min="1" value="${pn.start_from_physical_page || 1}" />
          </div>
          <div>
            <label>Starting displayed page number</label>
            <input type="number" id="pnStart" min="1" value="${pn.start_number || 1}" />
          </div>
        </div>
      </div>

      <div class="sub-card">
        <h3>B. Visibility &amp; Cycle Behaviour</h3>
        <div class="grid-2">
          <div>
            <label>Which pages display page numbers?</label>
            <select id="pnMode">
              <option value="writeup_only" ${pn.mode === "writeup_only" ? "selected" : ""}>Program pages only (Original)</option>
              <option value="program_and_cycle" ${pn.mode === "program_and_cycle" ? "selected" : ""}>Program Pages + Cycle Divider Pages Only</option>
              <option value="all" ${pn.mode === "all" ? "selected" : ""}>All pages</option>
              <option value="output_only" ${pn.mode === "output_only" ? "selected" : ""}>Output pages only</option>
              <option value="program_and_output" ${pn.mode === "program_and_output" ? "selected" : ""}>Both Program and Output pages</option>
              <option value="program_output_no_cycle" ${pn.mode === "program_output_no_cycle" ? "selected" : ""}>Program &amp; Output (exclude cycle dividers)</option>
              <option value="cycle_only" ${pn.mode === "cycle_only" ? "selected" : ""}>Cycle divider pages only</option>
              <option value="custom" ${pn.mode === "custom" ? "selected" : ""}>Custom page selection</option>
              <option value="none" ${pn.mode === "none" ? "selected" : ""}>No page numbers</option>
            </select>
          </div>
          <div>
            <label>Cycle Numbering Behaviour</label>
            <select id="pnScope">
              <option value="continuous" ${pn.scope === "continuous" ? "selected" : ""}>Continue numbering across all cycles</option>
              <option value="per_cycle" ${pn.scope === "per_cycle" ? "selected" : ""}>Restart numbering at each cycle</option>
            </select>
          </div>
        </div>
        <div id="pnCustomBoxes" style="display:${pn.mode === "custom" ? "block" : "none"}; margin-top:10px; padding:10px; background:var(--bg-subtle); border-radius:6px;">
          <div style="display:flex; gap:14px; flex-wrap:wrap; margin-bottom:8px;">
            <label class="toggle-row"><input type="checkbox" id="pnCustProg" ${cp.program ? "checked" : ""} /> Program Pages</label>
            <label class="toggle-row"><input type="checkbox" id="pnCustOut" ${cp.output ? "checked" : ""} /> Output Pages</label>
            <label class="toggle-row"><input type="checkbox" id="pnCustCycle" ${cp.cycle ? "checked" : ""} /> Cycle Dividers</label>
            <label class="toggle-row"><input type="checkbox" id="pnCustBlank" ${cp.blank ? "checked" : ""} /> Blank Pages</label>
          </div>
          <div>
            <label>Hide numbering on specific physical PDF pages (e.g. 1-2, 5)</label>
            <input type="text" id="pnSkipPages" value="${pn.custom_skip_pages || ""}" placeholder="e.g. 1-2" />
          </div>
        </div>
        <div class="toggle-grid" style="margin-top:10px;">
          <label class="toggle-row"><input type="checkbox" id="pnIncludeCycleCount" ${pn.include_cycle_in_count ? "checked" : ""} /> Include cycle divider pages in page count</label>
          <label class="toggle-row"><input type="checkbox" id="pnCountHidden" ${pn.count_hidden_pages ? "checked" : ""} /> Count hidden pages in numbering sequence (e.g. skip printed number on Output, keep sequence)</label>
          <label class="toggle-row"><input type="checkbox" id="pnHideOnCycle" ${pn.hide_on_cycle !== false ? "checked" : ""} /> Hide printed number on cycle divider pages (except in Cycle-only / Program+Cycle modes)</label>
        </div>
      </div>

      <div class="sub-card">
        <h3>C. Number Format, Position &amp; Appearance</h3>
        <div class="grid-3">
          <div>
            <label>Number Format</label>
            <select id="pnStyle">
              <option value="arabic" ${pn.style === "arabic" ? "selected" : ""}>1, 2, 3, 4</option>
              <option value="arabic_pad" ${pn.style === "arabic_pad" ? "selected" : ""}>01, 02, 03, 04</option>
              <option value="roman" ${pn.style === "roman" ? "selected" : ""}>I, II, III, IV</option>
              <option value="roman_lower" ${pn.style === "roman_lower" ? "selected" : ""}>i, ii, iii, iv</option>
            </select>
          </div>
          <div><label>Prefix</label><input type="text" id="pnPrefix" value="${pn.prefix || ""}" placeholder="e.g. Page " /></div>
          <div><label>Suffix</label><input type="text" id="pnSuffix" value="${pn.suffix || ""}" placeholder="e.g. ." /></div>
          <div>
            <label>Vertical Position</label>
            <select id="pnPosV">
              <option value="bottom" ${pn.position_v === "bottom" ? "selected" : ""}>Bottom</option>
              <option value="top" ${pn.position_v === "top" ? "selected" : ""}>Top</option>
            </select>
          </div>
          <div>
            <label>Horizontal Position</label>
            <select id="pnPosH">
              <option value="left" ${pn.position_h === "left" ? "selected" : ""}>Left</option>
              <option value="center" ${pn.position_h === "center" ? "selected" : ""}>Centre</option>
              <option value="right" ${pn.position_h === "right" ? "selected" : ""}>Right</option>
            </select>
          </div>
          <div><label>Font Family</label><input type="text" id="pnFont" value="${pn.font || "Calibri"}" /></div>
          <div><label>Font Size (pt)</label><input type="number" id="pnSize" min="6" max="24" value="${pn.size_pt || 8}" /></div>
          <div>
            <label>Font Weight</label>
            <select id="pnWeight">
              <option value="normal" ${pn.weight !== "bold" ? "selected" : ""}>Normal</option>
              <option value="bold" ${pn.weight === "bold" ? "selected" : ""}>Bold</option>
            </select>
          </div>
          <div class="advanced-only"><label>Text Colour (Hex)</label><input type="text" id="pnColor" value="${pn.color || "#000000"}" /></div>
          <div class="advanced-only"><label>Edge Distance (pt)</label><input type="number" id="pnEdgeDist" value="${pn.edge_distance_pt || 21}" /></div>
        </div>
      </div>

      <div class="sub-card">
        <h3>D. Visual Page Numbering Preview</h3>
        <div id="numberingPlanPreview" class="plan-preview-list">Loading preview...</div>
      </div>
    `;

    const refreshAllPn = () => {
      S.renderLivePreview();
      S.refreshNumberingPlanPreview();
    };
    document.getElementById("pnStartPhys").oninput = (e) => { pn.start_from_physical_page = Math.max(1, parseInt(e.target.value, 10) || 1); refreshAllPn(); };
    document.getElementById("pnStart").oninput = (e) => { pn.start_number = Math.max(1, parseInt(e.target.value, 10) || 1); refreshAllPn(); };
    document.getElementById("pnMode").onchange = (e) => {
      pn.mode = e.target.value;
      document.getElementById("pnCustomBoxes").style.display = pn.mode === "custom" ? "block" : "none";
      refreshAllPn();
    };
    document.getElementById("pnScope").onchange = (e) => { pn.scope = e.target.value; refreshAllPn(); };
    document.getElementById("pnCustProg").onchange = (e) => { cp.program = e.target.checked; refreshAllPn(); };
    document.getElementById("pnCustOut").onchange = (e) => { cp.output = e.target.checked; refreshAllPn(); };
    document.getElementById("pnCustCycle").onchange = (e) => { cp.cycle = e.target.checked; refreshAllPn(); };
    document.getElementById("pnCustBlank").onchange = (e) => { cp.blank = e.target.checked; refreshAllPn(); };
    document.getElementById("pnSkipPages").oninput = (e) => { pn.custom_skip_pages = e.target.value; refreshAllPn(); };
    document.getElementById("pnIncludeCycleCount").onchange = (e) => { pn.include_cycle_in_count = e.target.checked; refreshAllPn(); };
    document.getElementById("pnCountHidden").onchange = (e) => { pn.count_hidden_pages = e.target.checked; refreshAllPn(); };
    document.getElementById("pnHideOnCycle").onchange = (e) => { pn.hide_on_cycle = e.target.checked; refreshAllPn(); };
    document.getElementById("pnStyle").onchange = (e) => { pn.style = e.target.value; refreshAllPn(); };
    document.getElementById("pnSize").oninput = (e) => { pn.size_pt = parseFloat(e.target.value) || 8; S.config.sizes.page_num_pt = pn.size_pt; S.renderLivePreview(); };
    document.getElementById("pnPrefix").oninput = (e) => { pn.prefix = e.target.value; refreshAllPn(); };
    document.getElementById("pnSuffix").oninput = (e) => { pn.suffix = e.target.value; refreshAllPn(); };
    document.getElementById("pnFont").oninput = (e) => { pn.font = e.target.value; S.config.fonts.footer = pn.font; S.renderLivePreview(); };
    document.getElementById("pnPosV").onchange = (e) => { pn.position_v = e.target.value; refreshAllPn(); };
    document.getElementById("pnPosH").onchange = (e) => { pn.position_h = e.target.value; refreshAllPn(); };
    document.getElementById("pnWeight").onchange = (e) => { pn.weight = e.target.value; S.renderLivePreview(); };
    const pnColor = document.getElementById("pnColor");
    if (pnColor) pnColor.oninput = (e) => { pn.color = e.target.value; S.renderLivePreview(); };
    const pnEdge = document.getElementById("pnEdgeDist");
    if (pnEdge) pnEdge.oninput = (e) => { pn.edge_distance_pt = parseFloat(e.target.value) || 21; S.config.margins.footskip_pt = pn.edge_distance_pt; };
  };

  S.refreshNumberingPlanPreview = async function () {
    const box = document.getElementById("numberingPlanPreview");
    if (!box || !S.config) return;
    try {
      const data = await apiJson("/api/preview-numbering", "POST", { config: S.config });
      const pages = data.pages || [];
      if (!pages.length) {
        box.innerHTML = `<div class="hint">Add at least one program to preview page numbering.</div>`;
        return;
      }
      const pn = S.config.page_numbering || {};
      const posAlign = pn.position_h === "left" ? "left" : (pn.position_h === "right" ? "right" : "center");
      const isTop = pn.position_v === "top";
      box.innerHTML = `
        <div class="pn-visual-strip">
          ${pages.map((p) => {
            const numHtml = `<div class="pn-mini-num ${p.numbered ? "" : "hidden"}" style="text-align:${posAlign};">${p.displayed_number}</div>`;
            return `
              <div class="pn-mini-page ${p.numbered ? "" : "unnumbered"}" title="${p.label}">
                ${isTop ? numHtml : ""}
                <div>
                  <div class="pn-mini-badge">PDF p.${p.physical_page} • ${p.type}</div>
                  <div style="font-size:0.68rem; color:var(--text-secondary); margin-top:4px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${p.label}</div>
                </div>
                ${!isTop ? numHtml : ""}
              </div>
            `;
          }).join("")}
        </div>
        <table class="plan-table" style="margin-top:8px;">
          <thead><tr><th>PDF Page</th><th>Type</th><th>Content</th><th>Displayed Number</th></tr></thead>
          <tbody>
            ${pages.map((p) => `
              <tr>
                <td>${p.physical_page}</td>
                <td><span class="badge">${p.type}</span></td>
                <td>${p.label}</td>
                <td><strong>${p.displayed_number}</strong></td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      `;
    } catch (err) {
      box.innerHTML = `<div class="hint">Preview unavailable: ${err.message}</div>`;
    }
  };

  /* ---------------- TAB 5: LAYOUT & ARRANGEMENT ---------------- */
  S.renderArrangementTab = function () {
    const el = document.getElementById("tab-arrangement");
    if (!el) return;
    const arr = S.config.arrangement;

    el.innerHTML = `
      <div class="sub-card">
        <h3>Page Management Mode</h3>
        <div class="grid-2">
          <label class="radio-card ${arr.layout_mode === "automatic" ? "active" : ""}">
            <input type="radio" name="layoutMode" value="automatic" ${arr.layout_mode === "automatic" ? "checked" : ""} />
            <div>
              <strong>Automatic Layout</strong>
              <div class="hint">Fits content into available space, continues long programs, and avoids accidental blank pages.</div>
            </div>
          </label>
          <label class="radio-card ${arr.layout_mode === "manual" ? "active" : ""}">
            <input type="radio" name="layoutMode" value="manual" ${arr.layout_mode === "manual" ? "checked" : ""} />
            <div>
              <strong>Manual Layout</strong>
              <div class="hint">Enables per-experiment page breaks, intentional blank pages, and custom placement overrides in the Experiment form.</div>
            </div>
          </label>
        </div>
        <label class="toggle-row" style="margin-top:10px;">
          <input type="checkbox" id="arrAvoidBlanks" ${arr.avoid_blank_pages ? "checked" : ""} /> Avoid unnecessary blank pages in automatic mode
        </label>
      </div>

      <div class="sub-card">
        <h3>Program &amp; Output Page Arrangement</h3>
        <select id="arrPageArrangement">
          <option value="two_sided_spread" ${arr.page_arrangement === "two_sided_spread" ? "selected" : ""}>Two-sided Spread (Output on Left page, Program on Right page)</option>
          <option value="separate_pages" ${arr.page_arrangement === "separate_pages" ? "selected" : ""}>Program and Output on Separate Pages (Program first, then Output)</option>
          <option value="program_then_output" ${arr.page_arrangement === "program_then_output" ? "selected" : ""}>Program followed immediately by Output</option>
          <option value="output_then_program" ${arr.page_arrangement === "output_then_program" ? "selected" : ""}>Output followed immediately by Program</option>
          <option value="same_page_if_fits" ${arr.page_arrangement === "same_page_if_fits" ? "selected" : ""}>Program and Output on Same Page whenever space permits</option>
          <option value="auto_space" ${arr.page_arrangement === "auto_space" ? "selected" : ""}>Automatically arrange based on available space</option>
          <option value="custom" ${arr.page_arrangement === "custom" ? "selected" : ""}>Custom per-experiment arrangement</option>
        </select>
      </div>

      <div class="sub-card">
        <h3>Output Screenshot Placement</h3>
        <select id="arrOutputPlacement">
          <option value="auto_pack" ${arr.output_placement === "auto_pack" ? "selected" : ""}>Automatically group &amp; resize to available space</option>
          <option value="one_per_page" ${arr.output_placement === "one_per_page" ? "selected" : ""}>One screenshot per page</option>
          <option value="multiple_per_page" ${arr.output_placement === "multiple_per_page" ? "selected" : ""}>Multiple screenshots per page (compact)</option>
          <option value="new_page" ${arr.output_placement === "new_page" ? "selected" : ""}>Always start screenshots on a new page</option>
          <option value="same_page" ${arr.output_placement === "same_page" ? "selected" : ""}>Continue on same page when possible</option>
          <option value="auto_resize" ${arr.output_placement === "auto_resize" ? "selected" : ""}>Auto-resize to fit page</option>
        </select>
      </div>
    `;

    el.querySelectorAll('input[name="layoutMode"]').forEach((r) => {
      r.onchange = (e) => {
        arr.layout_mode = e.target.value;
        S.renderArrangementTab();
        S.syncExperimentFormExtras();
      };
    });
    document.getElementById("arrAvoidBlanks").onchange = (e) => {
      arr.avoid_blank_pages = e.target.checked;
      S.refreshNumberingPlanPreview();
    };
    document.getElementById("arrPageArrangement").onchange = (e) => {
      arr.page_arrangement = e.target.value;
      S.renderLivePreview();
      S.refreshNumberingPlanPreview();
    };
    document.getElementById("arrOutputPlacement").onchange = (e) => {
      arr.output_placement = e.target.value;
      S.renderLivePreview();
    };
  };

  /* ---------------- TAB 6: PAGE DESIGN & TYPOGRAPHY ---------------- */
  S.renderDesignTab = function () {
    const el = document.getElementById("tab-design");
    if (!el) return;
    const c = S.config;
    const m = c.margins;
    const b = c.border;
    const f = c.fonts;
    const sz = c.sizes;
    const pd = c.page_design;

    el.innerHTML = `
      <div class="sub-card">
        <h3>Paper, Orientation &amp; Visual Margins</h3>
        <p class="hint" style="margin-top:0; margin-bottom:10px;">Margins control the blank space between the edge of the paper and your content.</p>
        <div class="grid-3">
          <div>
            <label>Page Size</label>
            <select id="desPaper">
              <option value="a4paper" ${c.paper === "a4paper" ? "selected" : ""}>A4 (210 × 297 mm)</option>
              <option value="letterpaper" ${c.paper === "letterpaper" ? "selected" : ""}>Letter (8.5 × 11 in)</option>
              <option value="legalpaper" ${c.paper === "legalpaper" ? "selected" : ""}>Legal (8.5 × 14 in)</option>
              <option value="a5paper" ${c.paper === "a5paper" ? "selected" : ""}>A5 (148 × 210 mm)</option>
            </select>
          </div>
          <div>
            <label>Orientation</label>
            <select id="desOrient">
              <option value="portrait" ${c.orientation !== "landscape" ? "selected" : ""}>Portrait</option>
              <option value="landscape" ${c.orientation === "landscape" ? "selected" : ""}>Landscape</option>
            </select>
          </div>
          <div class="advanced-only">
            <label>Page Background (Hex)</label>
            <input type="text" id="desBgColor" value="${pd.background_color || ""}" placeholder="e.g. #FFFFFF (blank=white)" />
          </div>
        </div>
        <div class="margin-diagram">
          <div style="grid-area:top; text-align:center;">
            <label style="margin:0 0 2px;">Top (mm)</label>
            <input type="number" step="0.5" id="desTop" value="${m.top_mm}" style="width:76px; text-align:center;" />
          </div>
          <div style="grid-area:left; text-align:center;">
            <label style="margin:0 0 2px;">Left (mm)</label>
            <input type="number" step="0.5" id="desLR" value="${m.left_mm}" style="width:68px; text-align:center;" />
          </div>
          <div class="margin-box-center">Printable Content Area</div>
          <div style="grid-area:right; text-align:center;">
            <label style="margin:0 0 2px;">Right (mm)</label>
            <input type="number" step="0.5" id="desRight" value="${m.right_mm}" style="width:68px; text-align:center;" />
          </div>
          <div style="grid-area:bottom; text-align:center;">
            <label style="margin:0 0 2px;">Bottom (mm)</label>
            <input type="number" step="0.5" id="desBot" value="${m.bottom_mm}" style="width:76px; text-align:center;" />
          </div>
        </div>
      </div>

      <div class="sub-card">
        <h3>Page Border</h3>
        <label class="toggle-row"><input type="checkbox" id="desBorderOn" ${b.enabled ? "checked" : ""} /> Enable Page Border</label>
        <div class="grid-3" style="margin-top:8px;">
          <div>
            <label>Border Style</label>
            <select id="desBorderStyle">
              <option value="solid" ${b.style === "solid" ? "selected" : ""}>Solid</option>
              <option value="dashed" ${b.style === "dashed" ? "selected" : ""}>Dashed</option>
              <option value="dotted" ${b.style === "dotted" ? "selected" : ""}>Dotted</option>
              <option value="double" ${b.style === "double" ? "selected" : ""}>Double</option>
            </select>
          </div>
          <div>
            <label>Border Position</label>
            <select id="desBorderPos">
              <option value="all" ${b.position === "all" ? "selected" : ""}>All Pages</option>
              <option value="writeup_only" ${b.position === "writeup_only" ? "selected" : ""}>Program Pages Only</option>
              <option value="output_only" ${b.position === "output_only" ? "selected" : ""}>Output Pages Only</option>
            </select>
          </div>
          <div><label>Thickness (pt)</label><input type="number" step="0.1" id="desBorderThick" value="${b.thickness_pt}" /></div>
          <div><label>Inset from Edge (pt)</label><input type="number" step="1" id="desBorderInset" value="${b.inset_pt}" /></div>
          <div><label>Border Color</label><input type="text" id="desBorderColor" value="${b.color || "black"}" /></div>
        </div>
      </div>

      <div class="sub-card">
        <h3>Typography &amp; Spacing</h3>
        <div class="grid-3">
          <div>
            <label>Main Font Family</label>
            <select id="desMainFontSel" style="margin-bottom:4px;">
              ${["Times New Roman", "Calibri", "Georgia", "Arial", "Cambria", "Garamond", "Verdana", "Trebuchet MS", "Courier New", "Consolas"].map((fn) => `<option value="${fn}" ${(f.main || "Times New Roman") === fn ? "selected" : ""}>${fn}</option>`).join("")}
              <option value="__custom__" ${!["Times New Roman", "Calibri", "Georgia", "Arial", "Cambria", "Garamond", "Verdana", "Trebuchet MS", "Courier New", "Consolas"].includes(f.main || "Times New Roman") ? "selected" : ""}>Custom Font...</option>
            </select>
            <input type="text" id="desMainFont" value="${f.main || "Times New Roman"}" placeholder="Or type any installed font" />
          </div>
          <div>
            <label>Heading Font (blank=Main)</label>
            <select id="desHeadFontSel" style="margin-bottom:4px;">
              <option value="" ${!f.heading ? "selected" : ""}>Same as Main Font</option>
              ${["Times New Roman", "Calibri", "Georgia", "Arial", "Cambria", "Garamond", "Verdana", "Trebuchet MS"].map((fn) => `<option value="${fn}" ${f.heading === fn ? "selected" : ""}>${fn}</option>`).join("")}
              <option value="__custom__" ${f.heading && !["Times New Roman", "Calibri", "Georgia", "Arial", "Cambria", "Garamond", "Verdana", "Trebuchet MS"].includes(f.heading) ? "selected" : ""}>Custom Font...</option>
            </select>
            <input type="text" id="desHeadFont" value="${f.heading || ""}" placeholder="Blank = Main Font" />
          </div>
          <div>
            <label>Code Font (blank=Main)</label>
            <select id="desCodeFontSel" style="margin-bottom:4px;">
              <option value="" ${!f.code ? "selected" : ""}>Same as Main Font</option>
              ${["Consolas", "Courier New", "Times New Roman", "Calibri"].map((fn) => `<option value="${fn}" ${f.code === fn ? "selected" : ""}>${fn}</option>`).join("")}
              <option value="__custom__" ${f.code && !["Consolas", "Courier New", "Times New Roman", "Calibri"].includes(f.code) ? "selected" : ""}>Custom Font...</option>
            </select>
            <input type="text" id="desCodeFont" value="${f.code || ""}" placeholder="Blank = Main Font" />
          </div>
          <div><label>Title Size (pt)</label><input type="number" id="desTitlePt" value="${sz.exp_title_pt}" /></div>
          <div><label>Body / Aim Size (pt)</label><input type="number" id="desAimPt" value="${sz.aim_pt}" /></div>
          <div><label>Code Size (pt)</label><input type="number" id="desCodePt" value="${sz.code_pt}" /></div>
          <div><label>Line Spacing (pt)</label><input type="number" id="desLeadPt" value="${sz.code_leading_pt}" /></div>
          <div>
            <label>Paragraph Spacing (pt)</label>
            <input type="number" id="desParPt" value="${pd.paragraph_spacing_pt || 0}" style="margin-bottom:4px;" />
            <div style="display:flex; gap:4px; flex-wrap:wrap;">
              ${[0, 2, 4, 6, 8].map((pt) => `<button type="button" class="btn btn-sm" data-par-preset="${pt}">${pt}pt</button>`).join("")}
            </div>
          </div>
          <div>
            <label>Title Alignment</label>
            <select id="desTitleAlign">
              <option value="center" ${pd.title_alignment === "center" ? "selected" : ""}>Center</option>
              <option value="left" ${pd.title_alignment === "left" ? "selected" : ""}>Left</option>
              <option value="right" ${pd.title_alignment === "right" ? "selected" : ""}>Right</option>
            </select>
          </div>
        </div>
      </div>

      <div class="sub-card">
        <h3>Code, Images &amp; Header/Footer</h3>
        <div class="grid-3">
          <div>
            <label>Code Frame</label>
            <select id="desCodeFrame">
              <option value="none" ${pd.code_frame === "none" ? "selected" : ""}>None</option>
              <option value="single" ${pd.code_frame === "single" ? "selected" : ""}>Box Frame</option>
              <option value="leftline" ${pd.code_frame === "leftline" ? "selected" : ""}>Left Accent Line</option>
            </select>
          </div>
          <div><label>Code Bg Color (Hex)</label><input type="text" id="desCodeBg" value="${pd.code_bg_color || ""}" placeholder="#F8FAFC" /></div>
          <div>
            <label>Image Alignment</label>
            <select id="desImgAlign">
              <option value="center" ${pd.image_alignment === "center" ? "selected" : ""}>Center</option>
              <option value="left" ${pd.image_alignment === "left" ? "selected" : ""}>Left</option>
              <option value="right" ${pd.image_alignment === "right" ? "selected" : ""}>Right</option>
            </select>
          </div>
          <div><label>Image Max Width (%)</label><input type="range" min="40" max="100" id="desImgWidth" value="${pd.image_max_width_pct || 100}" /></div>
          <div><label>Custom Header Text</label><input type="text" id="desHdrTxt" value="${pd.header_text || ""}" placeholder="Optional header" /></div>
          <div><label>Custom Footer Text</label><input type="text" id="desFtrTxt" value="${pd.footer_text || ""}" placeholder="Optional footer" /></div>
        </div>
        <label class="toggle-row" style="margin-top:8px;">
          <input type="checkbox" id="desLineNums" ${pd.code_show_line_numbers ? "checked" : ""} /> Show line numbers in source code
        </label>
      </div>
    `;

    const bind = (id, fn) => {
      const node = document.getElementById(id);
      node.oninput = node.onchange = (e) => {
        fn(e.target.type === "checkbox" ? e.target.checked : e.target.value);
        S.renderLivePreview();
      };
    };
    bind("desPaper", (v) => { c.paper = v; });
    bind("desOrient", (v) => { c.orientation = v; });
    bind("desBgColor", (v) => { pd.background_color = v; });
    bind("desTop", (v) => { m.top_mm = parseFloat(v) || 10; });
    bind("desBot", (v) => { m.bottom_mm = parseFloat(v) || 20; });
    bind("desLR", (v) => { m.left_mm = parseFloat(v) || 20; });
    bind("desRight", (v) => { m.right_mm = parseFloat(v) || 20; });
    bind("desBorderOn", (v) => { b.enabled = v; });
    bind("desBorderStyle", (v) => { b.style = v; });
    bind("desBorderPos", (v) => { b.position = v; });
    bind("desBorderThick", (v) => { b.thickness_pt = parseFloat(v) || 0.5; });
    bind("desBorderInset", (v) => { b.inset_pt = parseFloat(v) || 24; });
    bind("desBorderColor", (v) => { b.color = v; });
    bind("desMainFont", (v) => { f.main = v; });
    bind("desHeadFont", (v) => { f.heading = v; });
    bind("desCodeFont", (v) => { f.code = v; });
    document.getElementById("desMainFontSel").onchange = (e) => {
      if (e.target.value !== "__custom__") {
        f.main = e.target.value;
        document.getElementById("desMainFont").value = f.main;
        S.renderLivePreview();
      } else {
        document.getElementById("desMainFont").focus();
      }
    };
    document.getElementById("desHeadFontSel").onchange = (e) => {
      if (e.target.value !== "__custom__") {
        f.heading = e.target.value;
        document.getElementById("desHeadFont").value = f.heading;
        S.renderLivePreview();
      } else {
        document.getElementById("desHeadFont").focus();
      }
    };
    document.getElementById("desCodeFontSel").onchange = (e) => {
      if (e.target.value !== "__custom__") {
        f.code = e.target.value;
        document.getElementById("desCodeFont").value = f.code;
        S.renderLivePreview();
      } else {
        document.getElementById("desCodeFont").focus();
      }
    };
    el.querySelectorAll("[data-par-preset]").forEach((btn) => {
      btn.onclick = () => {
        const pt = parseFloat(btn.dataset.parPreset) || 0;
        pd.paragraph_spacing_pt = pt;
        document.getElementById("desParPt").value = pt;
        S.renderLivePreview();
      };
    });
    bind("desTitlePt", (v) => { sz.exp_title_pt = parseFloat(v) || 16; });
    bind("desAimPt", (v) => { sz.aim_pt = parseFloat(v) || 12; sz.result_pt = sz.aim_pt; });
    bind("desCodePt", (v) => { sz.code_pt = parseFloat(v) || 12; });
    bind("desLeadPt", (v) => { sz.code_leading_pt = parseFloat(v) || 16; sz.aim_leading_pt = sz.code_leading_pt; sz.result_leading_pt = sz.code_leading_pt; });
    bind("desParPt", (v) => { pd.paragraph_spacing_pt = parseFloat(v) || 0; });
    bind("desTitleAlign", (v) => { pd.title_alignment = v; });
    bind("desCodeFrame", (v) => { pd.code_frame = v; });
    bind("desCodeBg", (v) => { pd.code_bg_color = v; });
    bind("desImgAlign", (v) => { pd.image_alignment = v; });
    bind("desImgWidth", (v) => { pd.image_max_width_pct = parseInt(v, 10) || 100; });
    bind("desHdrTxt", (v) => { pd.header_text = v; });
    bind("desFtrTxt", (v) => { pd.footer_text = v; });
    bind("desLineNums", (v) => { pd.code_show_line_numbers = v; });
  };

  /* ---------------- LIVE VISUAL DOCUMENT PREVIEW ---------------- */
  S.renderLivePreview = function () {
    const host = document.getElementById("liveDocPreview");
    if (!host || !S.config) return;
    const c = S.config;
    const pd = c.page_design || {};
    const b = c.border || {};
    const h = c.headings || {};
    const n = c.numbering || {};
    const pn = c.page_numbering || {};
    const cl = c.cycle_layout || {};
    const isLand = c.orientation === "landscape";

    const borderCss = b.enabled
      ? `border: ${Math.max(1, Math.round(b.thickness_pt * 1.5))}px ${b.style === "double" ? "double" : (b.style || "solid")} ${b.color || "#111"};`
      : "border: 1px dashed #e2e8f0;";
    const bgCss = pd.background_color ? `background:${pd.background_color};` : "background:#fff;";
    const fontCss = `font-family: "${c.fonts.main || "Times New Roman"}", serif;`;

    const pnPreview = (type) => {
      if (pn.mode === "none") return "";
      const show =
        pn.mode === "all" ||
        (pn.mode === "writeup_only" && type === "program") ||
        (pn.mode === "output_only" && type === "output") ||
        (pn.mode === "program_and_output" && (type === "program" || type === "output")) ||
        (pn.mode === "cycle_only" && type === "cycle") ||
        (pn.mode === "custom" && pn.custom_pages && pn.custom_pages[type]);
      if (!show) return "";
      const txt = formatPreviewPageNum(pn.start_number || 1, pn);
      return `<div class="pv-pagenum pv-${pn.position_v || "bottom"} pv-${pn.position_h || "center"}">${txt}</div>`;
    };

    const expNumStr = formatExpNumberPreview(1, 1, c);
    const titleStr = (c.layout.uppercase_title ? "STATIC WEBPAGE FOR COLLEGE" : "Static Webpage for College");
    const fullTitle = n.title_with_number ? `${expNumStr}. ${titleStr}` : titleStr;

    const sectionsHtml = (h.sections || [])
      .filter((s) => s.enabled)
      .map((s) => {
        const lbl = applyCap(s.label || "", s.capitalization || "upper");
        const align = s.alignment || "left";
        const weight = s.weight === "normal" ? "400" : "700";
        const hdr = `<div style="text-align:${align}; font-weight:${weight}; font-size:10px; margin-top:6px;">${lbl}</div>`;
        if (s.id === "aim") {
          return hdr + `<div style="padding-left:12px; font-size:8.5px;">• Develop a static webpage for the college.</div>`;
        }
        if (s.id === "program") {
          const codeStyle = [
            pd.code_bg_color ? `background:${pd.code_bg_color};` : "",
            pd.code_frame === "single" ? "border:1px solid #cbd5e1;" : "",
            pd.code_frame === "leftline" ? "border-left:2px solid #64748b;" : "",
            "padding:4px 6px; font-family:monospace; font-size:7.5px; margin-top:2px;",
          ].join("");
          return hdr + `<div style="${codeStyle}">${pd.code_show_line_numbers ? "1 " : ""}&lt;html&gt;&lt;body&gt;...&lt;/body&gt;&lt;/html&gt;</div>`;
        }
        if (s.id === "result") {
          return hdr + `<div style="padding-left:12px; font-size:8.5px;">The program has been executed successfully.</div>`;
        }
        return hdr + `<div style="padding-left:12px; font-size:8.5px; color:#64748b;">[Custom ${lbl} content]</div>`;
      })
      .join("");

    const outHdr = applyCap(h.output_heading || "OUTPUT:", h.output_heading_capitalization || "upper");

    host.innerHTML = `
      <div class="pv-stack ${isLand ? "pv-landscape" : ""}">
        ${cl.include_cycle_pages ? `
          <div class="pv-page" style="${bgCss} ${fontCss}">
            <div class="pv-inner" style="${b.position === "all" || !b.position ? borderCss : ""}">
              <div style="display:flex; flex-direction:column; align-items:center; justify-content:center; height:100%; font-weight:700; font-size:15px;">
                <span style="${cl.divider_style === "boxed" ? "border:1px solid #111; padding:8px 14px;" : ""}">
                  ${cl.divider_uppercase !== false ? (h.cycle_label || "CYCLE").toUpperCase() : (h.cycle_label || "CYCLE")} 1
                </span>
                ${cl.divider_subtitle ? `<span style="font-size:9px; font-weight:400; margin-top:4px;">${cl.divider_subtitle}</span>` : ""}
              </div>
              ${pnPreview("cycle")}
            </div>
          </div>
        ` : ""}
        <div class="pv-page" style="${bgCss} ${fontCss}">
          <div class="pv-inner" style="${b.position !== "output_only" ? borderCss : ""}">
            ${pd.header_text ? `<div class="pv-hdr">${pd.header_text}</div>` : ""}
            ${(n.show_cycle_on_meta && cl.show_cycle_on_every_page) ? `<div style="font-size:8.5px;">${h.cycle_meta_label || "Lab Cycle"}: 1 <span style="float:right;">${h.date_label || "Date"}: 18/09/2025</span></div>` : ""}
            ${n.show_meta_line !== false ? `<div style="font-size:8.5px;">${n.label || "Experiment"}: ${expNumStr}</div>` : ""}
            <div style="text-align:${pd.title_alignment || "center"}; font-weight:700; font-size:11px; margin:5px 0;">${fullTitle}</div>
            ${sectionsHtml}
            ${pd.footer_text ? `<div class="pv-ftr">${pd.footer_text}</div>` : ""}
            ${pnPreview("program")}
          </div>
        </div>
        <div class="pv-page" style="${bgCss} ${fontCss}">
          <div class="pv-inner" style="${b.position !== "writeup_only" ? borderCss : ""}">
            <div style="font-weight:700; font-size:10px; margin-top:8px;">${outHdr}</div>
            <div style="margin-top:10px; text-align:${pd.image_alignment || "center"};">
              <div style="display:inline-block; width:${pd.image_max_width_pct || 100}%; height:70px; background:#e2e8f0; border:1px solid #cbd5e1; line-height:70px; text-align:center; font-size:8px; color:#475569;">
                [Output Screenshot]
              </div>
            </div>
            ${pnPreview("output")}
          </div>
        </div>
      </div>
    `;
  };

  /* ---------------- SYNC EXPERIMENT FORM WITH CUSTOM SECTIONS & MANUAL MODE ---------------- */
  S.syncExperimentFormExtras = function () {
    if (!S.config) return;
    const customBox = document.getElementById("customSectionsContainer");
    const manualBox = document.getElementById("manualLayoutBox");
    if (customBox) {
      const customSecs = (S.config.headings.sections || []).filter((s) => s.is_custom && s.enabled);
      if (!customSecs.length) {
        customBox.innerHTML = "";
        customBox.style.display = "none";
      } else {
        customBox.style.display = "block";
        const existing = window.currentCustomSections || {};
        customBox.innerHTML = customSecs.map((s) => `
          <div class="section-box">
            <label>${s.label}</label>
            <textarea rows="3" data-custom-sec="${s.id}" placeholder="Enter ${s.label} content...">${existing[s.id] || ""}</textarea>
          </div>
        `).join("");
        customBox.querySelectorAll("[data-custom-sec]").forEach((ta) => {
          ta.oninput = (e) => {
            window.currentCustomSections = window.currentCustomSections || {};
            window.currentCustomSections[e.target.dataset.customSec] = e.target.value;
          };
        });
      }
    }
    if (manualBox) {
      const isManual = S.config.arrangement && S.config.arrangement.layout_mode === "manual";
      manualBox.style.display = isManual ? "block" : "none";
    }
  };
})();
