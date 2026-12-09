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
          if (!inNestedUl) { out.push("<ul>"); inNestedUl = true; }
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

  function mountMiniToolbar(toolbarEl, edEl, onChange) {
    toolbarEl.innerHTML = `
      <button type="button" class="btn btn-sm" data-we="undo" title="Undo">↩</button>
      <button type="button" class="btn btn-sm" data-we="redo" title="Redo">↪</button>
      <span class="word-tb-sep"></span>
      <button type="button" class="btn btn-sm" data-we="bold" title="Bold"><strong>B</strong></button>
      <button type="button" class="btn btn-sm" data-we="italic" title="Italic"><em>I</em></button>
      <button type="button" class="btn btn-sm" data-we="underline" title="Underline"><u>U</u></button>
      <span class="word-tb-sep"></span>
      <button type="button" class="btn btn-sm" data-we="justifyLeft" title="Align Left">⯇</button>
      <button type="button" class="btn btn-sm" data-we="justifyCenter" title="Center">≡</button>
      <button type="button" class="btn btn-sm" data-we="justifyRight" title="Align Right">⯈</button>
      <button type="button" class="btn btn-sm" data-we="justifyFull" title="Justify">☰</button>
      <span class="word-tb-sep"></span>
      <button type="button" class="btn btn-sm" data-we="insertOrderedList" title="Numbered List">1. List</button>
      <button type="button" class="btn btn-sm" data-we="insertUnorderedList" title="Bulleted List">• List</button>
      <button type="button" class="btn btn-sm" data-we="indent" title="Indent (Tab)">⇥</button>
      <button type="button" class="btn btn-sm" data-we="outdent" title="Outdent (Shift+Tab)">⇤</button>
    `;
    toolbarEl.querySelectorAll("[data-we]").forEach((btn) => {
      btn.onclick = () => {
        edEl.focus();
        const cmd = btn.dataset.we;
        if (cmd === "indent") indentListItem(edEl) || document.execCommand("indent");
        else if (cmd === "outdent") outdentListItem(edEl) || document.execCommand("outdent");
        else document.execCommand(cmd, false, null);
        if (onChange) onChange();
      };
    });
  }

  window.WordEditor = {
    plainTextToWordHtml,
    indentListItem,
    outdentListItem,
    attachWordBehavior,
    mountMiniToolbar,
  };
})();
