"use strict";

const form = document.querySelector("form[data-index]");
const input = form.querySelector("input");
const popup = form.querySelector(".search-popover");
const list = form.querySelector("ul");
const message = form.querySelector(".search-message");
const indexURL = new URL(form.dataset.index, document.baseURI);
let indexPromise;
let active = -1;
let revision = 0;

function loadIndex() {
  indexPromise ??= fetch(indexURL).then(response => {
    if (!response.ok) throw new Error("Search index unavailable");
    return response.json();
  }).catch(error => {
    indexPromise = undefined;
    throw error;
  });
  return indexPromise;
}

function show(open) {
  popup.hidden = !open;
  input.setAttribute("aria-expanded", String(open));
  if (!open) {
    revision++;
    select(-1);
  }
}

function select(index) {
  const current = list.children[active];
  if (current) current.setAttribute("aria-selected", "false");
  active = index;
  const next = list.children[active];
  if (next) {
    next.setAttribute("aria-selected", "true");
    input.setAttribute("aria-activedescendant", next.id);
    next.scrollIntoView({ block: "nearest" });
  } else {
    input.removeAttribute("aria-activedescendant");
  }
}

function score(entry, query) {
  const title = entry.title.toLowerCase();
  if (title === query) return 0;
  if (title.startsWith(query)) return 1;
  if (title.split(".").at(-1).startsWith(query)) return 2;
  const haystack = `${title} ${entry.context.toLowerCase()}`;
  return query.split(/[.\s]+/).every(word => haystack.includes(word)) ? 3 : Infinity;
}

async function search() {
  const request = ++revision;
  const query = input.value.trim().toLowerCase();
  list.replaceChildren();
  select(-1);
  if (!query) return show(false);
  message.textContent = "Loading search…";
  show(true);
  try {
    const entries = await loadIndex();
    if (request !== revision) return;
    const results = entries.map(entry => [score(entry, query), entry])
      .filter(([rank]) => Number.isFinite(rank))
      .sort(([a, first], [b, second]) => a - b || first.title.localeCompare(second.title))
      .slice(0, 16);
    for (const [, entry] of results) {
      const option = document.createElement("li");
      option.id = `search-option-${list.children.length}`;
      option.setAttribute("role", "option");
      option.setAttribute("aria-selected", "false");
      const link = document.createElement("a");
      link.href = new URL(entry.url, indexURL);
      link.tabIndex = -1;
      link.textContent = entry.title;
      const context = document.createElement("small");
      context.textContent = [entry.kind, entry.context].filter(Boolean).join(" · ");
      link.append(context);
      option.append(link);
      list.append(option);
    }
    message.textContent = results.length ? "" : "No matches.";
  } catch {
    if (request === revision) message.textContent = "Search is unavailable. Serve the site over HTTP to search.";
  }
}

input.addEventListener("input", search);
input.addEventListener("focus", () => { if (input.value) search(); });
document.addEventListener("pointerdown", event => {
  if (!form.contains(event.target)) show(false);
});
input.addEventListener("blur", event => {
  if (!form.contains(event.relatedTarget)) show(false);
});
input.addEventListener("keydown", event => {
  const count = list.children.length;
  if (event.key === "Escape") show(false);
  if (popup.hidden || !count || !["ArrowDown", "ArrowUp"].includes(event.key)) return;
  event.preventDefault();
  const delta = event.key === "ArrowDown" ? 1 : -1;
  select(active < 0 ? (delta > 0 ? 0 : count - 1) : (active + delta + count) % count);
});
form.addEventListener("submit", event => {
  event.preventDefault();
  const result = popup.hidden ? null : list.children[Math.max(active, 0)]?.querySelector("a");
  if (result) result.click();
});
