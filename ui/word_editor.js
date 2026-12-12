/* Shared Microsoft Word-Style Rich-Text Editor Component (used by AIM, Program Notes, and Output) */

(function () {
  function escapeHtml(str) {
    return String(str || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  function plainTextToWordHtml(text) {
    if (!text || !text.trim()) return "<p><br></p>";
    const lines = text.replace(/\r\n/g, "\n").replace(/\r/g, "\n").split("\n");
    const out = [];
    let inOl = false, inLi = false, inNestedUl = false, inTopUl = false;

    const closeNestedUl = () => { if (inNestedUl) { out.push("</ul>"); inNestedUl = false; } };
    const closeLi = () => { closeNestedUl(); if (inLi) { out.push("</li>"); inLi = false; } };
    const closeAll = () => {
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
          if (inOl) closeAll();
          if (!inTopUl) { out.push("<ul>"); inTopUl = true; }
          out.push(`<li>${body}</li>`);
        }
      } else {
        closeAll();
        out.push(`<p>${escapeHtml(s)}</p>`);
      }
    }
    closeAll();
    return out.join("");
  }

  /* Real DOM list indent/outdent so Tab & Shift+Tab never corrupt parent lists */
  function placeCaretAtStart(el) {
    const sel = window.getSelection();
    const range = document.createRange();
    range.selectNodeContents(el);
    range.collapse(true);
    sel.removeAllRanges();
    sel.addRange(range);
  }

  function findClosest(node, root, tag) {
    while (node && node !== root) {
      if (node.nodeType === 1 && node.tagName === tag) return node;
      node = node.parentNode;
    }
    return null;
  }

  function indentListItem(rootEl) {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount) return false;
    const li = findClosest(sel.anchorNode, rootEl, "LI");
    if (!li) return false;
    const prevLi = li.previousElementSibling;
    if (!prevLi || prevLi.tagName !== "LI") return true; // first item cannot be nested further

    const parentList = li.parentElement;
    const listTag = parentList.tagName === "OL" ? "OL" : "UL";
    let nested = prevLi.querySelector(`:scope > ${listTag}, :scope > ul, :scope > ol`);
    if (!nested) {
      nested = document.createElement(listTag);
      if (listTag === "UL") nested.setAttribute("type", "circle");
      prevLi.appendChild(nested);
    }
    nested.appendChild(li);
    placeCaretAtStart(li);
    return true;
  }

  function outdentListItem(rootEl) {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount) return false;
    const li = findClosest(sel.anchorNode, rootEl, "LI");
    if (!li) return false;
    const parentList = li.parentElement;
    if (!parentList || (parentList.tagName !== "UL" && parentList.tagName !== "OL")) return false;
    const outerLi = parentList.parentElement;
    if (!outerLi || outerLi.tagName !== "LI") return false; // already top-level
    const outerList = outerLi.parentElement;
    if (!outerList) return false;

    // Move any following siblings in parentList into a nested list inside li
    const following = [];
    let next = li.nextElementSibling;
    while (next) { following.push(next); next = next.nextElementSibling; }
    if (following.length) {
      let sub = document.createElement(parentList.tagName);
      following.forEach((sib) => sub.appendChild(sib));
      li.appendChild(sub);
    }
    outerList.insertBefore(li, outerLi.nextElementSibling);
    if (!parentList.children.length) parentList.remove();
    placeCaretAtStart(li);
    return true;
  }

  function attachWordBehavior(edEl, onChange) {
    edEl.addEventListener("keydown", (e) => {
      if (e.key === "Tab") {
        e.preventDefault();
        const handled = e.shiftKey ? outdentListItem(edEl) : indentListItem(edEl);
        if (!handled) {
          document.execCommand(e.shiftKey ? "outdent" : "indent", false, null);
        }
        if (onChange) onChange();
      }
    });

    edEl.addEventListener("paste", (e) => {
      const html = e.clipboardData?.getData("text/html");
      const plain = e.clipboardData?.getData("text/plain") || "";
      if (!html && plain && (/^\s*\d+\.\s+/m.test(plain) || /^\s*(?:[-*•]|o\s)\s+/m.test(plain))) {
        e.preventDefault();
        document.execCommand("insertHTML", false, plainTextToWordHtml(plain));
        if (onChange) onChange();
      }
    });

    if (onChange) {
      edEl.addEventListener("input", onChange);
    }
  }

  function applyStyleToCurrentBlock(rootEl, prop, val) {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount) return;
    let node = sel.anchorNode;
    while (node && node !== rootEl) {
      if (node.nodeType === 1 && /^(P|DIV|LI|H1|H2|H3|H4)$/.test(node.tagName)) {
        node.style[prop] = val;
        return;
      }
      node = node.parentNode;
    }
    // Fallback: apply to root if no block element found
    rootEl.style[prop] = val;
  }

  function applyFontSizeToSelection(rootEl, ptStr) {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount || sel.isCollapsed) return;
    document.execCommand("fontSize", false, "7");
    rootEl.querySelectorAll('font[size="7"]').forEach((f) => {
      const span = document.createElement("span");
      span.style.fontSize = ptStr;
      span.innerHTML = f.innerHTML;
      f.replaceWith(span);
    });
  }

  const FONT_OPTIONS = [
    "Times New Roman", "Calibri", "Georgia", "Arial", "Verdana",
    "Cambria", "Garamond", "Trebuchet MS", "Courier New", "Consolas"
  ];

  function styleClosestList(rootEl, tagName, attrVal) {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount) return;
    let node = sel.anchorNode;
    while (node && node !== rootEl) {
      if (node.nodeType === 1 && node.tagName === tagName) {
        node.setAttribute("type", attrVal);
        node.style.listStyleType = attrVal === "circle" ? "circle" : (attrVal === "square" ? "square" : (attrVal === "disc" ? "disc" : ""));
        break;
      }
      node = node.parentNode;
    }
  }

  function mountMiniToolbar(toolbarEl, edEl, onChange, opts = {}) {
    toolbarEl.classList.add("word-toolbar-compact");
    toolbarEl.innerHTML = `
      <button type="button" class="btn btn-sm" data-we="undo" title="Undo (Ctrl+Z)">↩</button>
      <button type="button" class="btn btn-sm" data-we="redo" title="Redo (Ctrl+Y)">↪</button>
      <span class="word-tb-sep"></span>
      <select data-we-font style="width:auto;max-width:118px;" title="Font family">
        ${FONT_OPTIONS.map((f) => `<option value="${f}">${f}</option>`).join("")}
        <option value="__custom__">Custom font...</option>
      </select>
      <select data-we-size style="width:auto;max-width:62px;" title="Font size">
        <option value="10pt">10 pt</option>
        <option value="11pt">11 pt</option>
        <option value="12pt" selected>12 pt</option>
        <option value="14pt">14 pt</option>
        <option value="16pt">16 pt</option>
        <option value="18pt">18 pt</option>
      </select>
      <button type="button" class="btn btn-sm" data-we="bold" title="Bold (Ctrl+B)"><strong>B</strong></button>
      <button type="button" class="btn btn-sm" data-we="italic" title="Italic (Ctrl+I)"><em>I</em></button>
      <button type="button" class="btn btn-sm" data-we="underline" title="Underline (Ctrl+U)"><u>U</u></button>
      <input type="color" data-we-color value="#000000" title="Text colour" style="width:24px;height:24px;padding:1px;border:1px solid var(--border-strong);border-radius:4px;cursor:pointer;flex-shrink:0;" />
      <input type="color" data-we-hilite value="#fef08a" title="Highlight colour" style="width:24px;height:24px;padding:1px;border:1px solid var(--border-strong);border-radius:4px;cursor:pointer;flex-shrink:0;" />
      <span class="word-tb-sep"></span>
      <button type="button" class="btn btn-sm" data-we="justifyLeft" title="Align Left">⯇</button>
      <button type="button" class="btn btn-sm" data-we="justifyCenter" title="Center">≡</button>
      <button type="button" class="btn btn-sm" data-we="justifyRight" title="Align Right">⯈</button>
      <button type="button" class="btn btn-sm" data-we="justifyFull" title="Justify">☰</button>
      <select data-we-lh style="width:auto;max-width:78px;" title="Line spacing">
        <option value="1.15">Line 1.15</option>
        <option value="1.35" selected>Line 1.35</option>
        <option value="1.5">Line 1.5</option>
        <option value="2.0">Line 2.0</option>
      </select>
      <select data-we-para style="width:auto;max-width:78px;" title="Paragraph Spacing">
        <option value="">Para Gap</option>
        <option value="0pt">0 pt</option>
        <option value="2pt">2 pt</option>
        <option value="4pt">4 pt</option>
        <option value="6pt">6 pt</option>
        <option value="8pt">8 pt</option>
        <option value="12pt">12 pt</option>
      </select>
      <span class="word-tb-sep"></span>
      <select data-we-numtype style="width:auto;max-width:62px;" title="Numbering style">
        <option value="1">1,2,3</option>
        <option value="A">A,B,C</option>
        <option value="I">I,II,III</option>
      </select>
      <button type="button" class="btn btn-sm" data-we="insertOrderedList" title="Numbered List">1.</button>
      <select data-we-bultype style="width:auto;max-width:68px;" title="Bullet style">
        <option value="disc">• Fill</option>
        <option value="circle">◦ Hol</option>
        <option value="square">▪ Sq</option>
      </select>
      <button type="button" class="btn btn-sm" data-we="insertUnorderedList" title="Bulleted List">•</button>
      <button type="button" class="btn btn-sm" data-we="indent" title="Indent (Tab)">⇥</button>
      <button type="button" class="btn btn-sm" data-we="outdent" title="Outdent (Shift+Tab)">⇤</button>
      <button type="button" class="btn btn-sm" data-we-find title="Find & Replace">Find</button>
    `;
    toolbarEl.querySelectorAll("[data-we]").forEach((btn) => {
      btn.onclick = () => {
        edEl.focus();
        const cmd = btn.dataset.we;
        if (cmd === "indent") indentListItem(edEl) || document.execCommand("indent");
        else if (cmd === "outdent") outdentListItem(edEl) || document.execCommand("outdent");
        else if (cmd === "insertOrderedList") {
          document.execCommand(cmd, false, null);
          styleClosestList(edEl, "OL", toolbarEl.querySelector("[data-we-numtype]").value);
        } else if (cmd === "insertUnorderedList") {
          document.execCommand(cmd, false, null);
          styleClosestList(edEl, "UL", toolbarEl.querySelector("[data-we-bultype]").value);
        } else document.execCommand(cmd, false, null);
        if (onChange) onChange();
      };
    });
    toolbarEl.querySelector("[data-we-numtype]").onchange = (e) => { edEl.focus(); styleClosestList(edEl, "OL", e.target.value); if (onChange) onChange(); };
    toolbarEl.querySelector("[data-we-bultype]").onchange = (e) => { edEl.focus(); styleClosestList(edEl, "UL", e.target.value); if (onChange) onChange(); };
    toolbarEl.querySelector("[data-we-color]").oninput = (e) => { edEl.focus(); document.execCommand("foreColor", false, e.target.value); if (onChange) onChange(); };
    toolbarEl.querySelector("[data-we-hilite]").oninput = (e) => { edEl.focus(); document.execCommand("hiliteColor", false, e.target.value); if (onChange) onChange(); };
    toolbarEl.querySelector("[data-we-lh]").onchange = (e) => { edEl.focus(); applyStyleToCurrentBlock(edEl, "lineHeight", e.target.value); if (onChange) onChange(); };
    toolbarEl.querySelector("[data-we-find]").onclick = () => {
      const f = prompt("Find text:");
      if (!f) return;
      const r = prompt(`Replace "${f}" with:`, "");
      if (r === null) return;
      edEl.innerHTML = edEl.innerHTML.split(escapeHtml(f)).join(escapeHtml(r));
      if (onChange) onChange();
    };
    toolbarEl.querySelector("[data-we-font]").onchange = (e) => {
      let font = e.target.value;
      if (font === "__custom__") {
        font = prompt("Enter font family name (e.g. Palatino, Book Antiqua):", "Times New Roman");
        if (!font) return;
      }
      edEl.focus();
      document.execCommand("fontName", false, font);
      if (onChange) onChange();
    };
    toolbarEl.querySelector("[data-we-size]").onchange = (e) => {
      edEl.focus();
      applyFontSizeToSelection(edEl, e.target.value);
      if (onChange) onChange();
    };
    toolbarEl.querySelector("[data-we-para]").onchange = (e) => {
      if (!e.target.value) return;
      edEl.focus();
      applyStyleToCurrentBlock(edEl, "marginBottom", e.target.value);
      if (onChange) onChange();
    };
  }

  function insertImageIntoEditor(edEl, filePath, caption, onChange) {
    if (!edEl || !filePath) return;
    edEl.focus();
    const imgUrl = "/api/image?path=" + encodeURIComponent(filePath);
    const capHtml = caption ? `<p style="text-align:center;font-size:10pt;"><i>${escapeHtml(caption)}</i></p>` : "";
    const html = `<p style="text-align:center;"><img src="${imgUrl}" data-path="${escapeHtml(filePath)}" style="max-width:80%;height:auto;" /></p>${capHtml}<p><br></p>`;
    document.execCommand("insertHTML", false, html);
    if (onChange) onChange();
  }

  function attachImageSupport(edEl, imgBarEl, onChange) {
    if (!edEl) return;
    let selectedImg = null;

    // Direct Ctrl+V image paste inside the document editor
    edEl.addEventListener("paste", async (e) => {
      const items = (e.clipboardData || window.clipboardData)?.items || [];
      for (const item of items) {
        if (item.type && item.type.startsWith("image/")) {
          e.preventDefault();
          const blob = item.getAsFile();
          if (!blob) return;
          const reader = new FileReader();
          reader.onload = async () => {
            try {
              const res = await fetch("/api/upload-output-base64", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ data_url: reader.result, filename: `pasted_${Date.now()}.png` }),
              });
              const data = await res.json();
              if (res.ok && data.path) {
                insertImageIntoEditor(edEl, data.path, "", onChange);
              }
            } catch (err) {
              console.error("Image paste upload failed:", err);
            }
          };
          reader.readAsDataURL(blob);
          return;
        }
      }
    });

    if (!imgBarEl) return;
    imgBarEl.innerHTML = `
      <strong>Selected Image:</strong>
      <button type="button" class="btn btn-sm" data-iw="25%">25%</button>
      <button type="button" class="btn btn-sm" data-iw="50%">50%</button>
      <button type="button" class="btn btn-sm" data-iw="75%">75%</button>
      <button type="button" class="btn btn-sm" data-iw="100%">100%</button>
      <span class="word-tb-sep"></span>
      <button type="button" class="btn btn-sm" data-ia="left">Left</button>
      <button type="button" class="btn btn-sm" data-ia="center">Center</button>
      <button type="button" class="btn btn-sm" data-ia="right">Right</button>
      <span class="word-tb-sep"></span>
      <button type="button" class="btn btn-sm" data-icap>Add Caption</button>
      <button type="button" class="btn btn-sm btn-danger" data-irm>Remove</button>
    `;

    edEl.addEventListener("click", (e) => {
      edEl.querySelectorAll("img.word-img-selected").forEach((im) => im.classList.remove("word-img-selected"));
      if (e.target && e.target.tagName === "IMG") {
        selectedImg = e.target;
        selectedImg.classList.add("word-img-selected");
        imgBarEl.style.display = "flex";
      } else {
        selectedImg = null;
        imgBarEl.style.display = "none";
      }
    });

    imgBarEl.querySelectorAll("[data-iw]").forEach((b) => {
      b.onclick = () => {
        if (!selectedImg) return;
        selectedImg.style.maxWidth = b.dataset.iw;
        selectedImg.style.width = b.dataset.iw;
        selectedImg.style.height = "auto";
        if (onChange) onChange();
      };
    });
    imgBarEl.querySelectorAll("[data-ia]").forEach((b) => {
      b.onclick = () => {
        if (!selectedImg) return;
        const p = selectedImg.closest("p,div");
        if (p && p !== edEl) p.style.textAlign = b.dataset.ia;
        if (onChange) onChange();
      };
    });
    imgBarEl.querySelector("[data-icap]").onclick = () => {
      if (!selectedImg) return;
      const cap = prompt("Image caption:", "");
      if (cap === null || !cap.trim()) return;
      const p = selectedImg.closest("p,div");
      const capEl = document.createElement("p");
      capEl.style.textAlign = "center";
      capEl.style.fontSize = "10pt";
      capEl.innerHTML = `<i>${escapeHtml(cap.trim())}</i>`;
      if (p && p !== edEl && p.parentNode) p.parentNode.insertBefore(capEl, p.nextSibling);
      else edEl.appendChild(capEl);
      if (onChange) onChange();
    };
    imgBarEl.querySelector("[data-irm]").onclick = () => {
      if (!selectedImg) return;
      selectedImg.remove();
      selectedImg = null;
      imgBarEl.style.display = "none";
      if (onChange) onChange();
    };
  }

  function stripEmptyListItems(html) {
    if (!html) return html;
    const tmp = document.createElement("div");
    tmp.innerHTML = html;
    tmp.querySelectorAll("li").forEach((li) => {
      const hasSubList = li.querySelector("ul, ol");
      const hasMedia = li.querySelector("img, table");
      const txt = (li.textContent || "").replace(/\u00a0/g, " ").trim();
      if (!txt && !hasSubList && !hasMedia) li.remove();
    });
    tmp.querySelectorAll("ul, ol").forEach((lst) => {
      if (!lst.querySelector("li")) lst.remove();
    });
    return tmp.innerHTML;
  }

  window.WordEditor = {
    plainTextToWordHtml,
    indentListItem,
    outdentListItem,
    attachWordBehavior,
    mountMiniToolbar,
    applyStyleToCurrentBlock,
    insertImageIntoEditor,
    attachImageSupport,
    stripEmptyListItems,
  };
})();
