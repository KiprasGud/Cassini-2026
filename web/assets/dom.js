// Create elements without interpreting data values as markup.
export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === 'className') el.className = value;
    else if (key === 'onclick') el.addEventListener('click', value);
    else el.setAttribute(key, String(value));
  }
  el.append(...children.filter((child) => child !== null && child !== undefined));
  return el;
}

/** Run fn(value) when a <select> choice is made on purpose: a mouse pick, Enter, or a choice in the opened list.
    Arrow keys on the closed select only move the selection (most browsers fire `change` for them, and a page
    reload on every arrow press traps keyboard users, WCAG 3.2.2); Escape or leaving the field undoes it. */
export function onSelectCommit(sel, fn) {
  let keyed = false;
  sel.dataset.committed = sel.value;
  sel.onkeydown = (e) => {
    if (e.key === 'Enter') { e.preventDefault(); keyed = false; if (sel.value !== sel.dataset.committed) fn(sel.value); return; }
    if (e.key === 'Escape') { keyed = false; sel.value = sel.dataset.committed; return; }
    keyed = /^(Arrow|Page|Home|End)/.test(e.key) && !e.altKey;
  };
  sel.onchange = () => { if (!keyed && sel.value !== sel.dataset.committed) fn(sel.value); };
  sel.onblur = () => { if (keyed) sel.value = sel.dataset.committed; keyed = false; };
}
