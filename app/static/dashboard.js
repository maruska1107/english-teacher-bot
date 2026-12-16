const dashboard = document.getElementById("dashboard");
const preferences = document.getElementById("preferences");
const telegramApp = window.Telegram?.WebApp;
const deviceTheme = matchMedia("(prefers-color-scheme: dark)");
const themeChoice = document.getElementById("appearance");

function applyAppearance() {
  const scheme = (telegramApp?.initData && telegramApp.colorScheme) || (deviceTheme.matches ? "dark" : "light");
  const theme = themeChoice.value === "auto" ? scheme : themeChoice.value;
  document.documentElement.dataset.theme = theme;
  const color = getComputedStyle(document.documentElement).getPropertyValue("--page-bg").trim();
  document.querySelector('meta[name="theme-color"]').content = color;
  if (telegramApp?.isVersionAtLeast?.("6.9")) {
    telegramApp.setHeaderColor?.(color);
    telegramApp.setBackgroundColor?.(color);
  }
}
try {
  const saved = localStorage.getItem("tutorhelper-theme");
  if (["light","dark"].includes(saved)) themeChoice.value = saved;
} catch {}
themeChoice.addEventListener("change", () => {
  try { localStorage.setItem("tutorhelper-theme", themeChoice.value); } catch {}
  applyAppearance();
});
applyAppearance();
telegramApp?.onEvent?.("themeChanged", applyAppearance);
deviceTheme.addEventListener?.("change", applyAppearance);

// Keep the select as the form value and validation source, including for Zoom.
function setupPickers(root) {
  for (const select of root.querySelectorAll("select:not([hidden])")) {
    const field = document.createElement("div");
    field.className = "picker";
    const trigger = document.createElement("button");
    trigger.type = "button";
    trigger.id = select.id + "-trigger";
    trigger.setAttribute("role", "combobox");
    trigger.setAttribute("aria-expanded", "false");
    trigger.setAttribute("aria-required", String(select.required));
    const label = select.labels[0];
    const menu = document.createElement("div");
    menu.id = select.id + "-menu";
    menu.hidden = true;
    menu.setAttribute("role", "listbox");
    menu.setAttribute("aria-label", label.textContent.trim());
    trigger.setAttribute("aria-controls", menu.id);
    const options = Array.from(select.options).filter(option => !option.disabled);
    const items = options.map((option, i) => {
      const row = document.createElement("div");
      row.id = menu.id + "-" + i;
      row.setAttribute("role", "option");
      row.textContent = option.text;
      row.onclick = () => choose(i);
      menu.append(row);
      return row;
    });
    let cursor = 0;
    function sync() {
      trigger.textContent = select.selectedOptions[0]?.text || "";
      trigger.disabled = select.disabled || !items.length;
      trigger.removeAttribute("aria-invalid");
      items.forEach((row, i) => row.setAttribute("aria-selected", String(options[i].selected)));
    }
    function highlight(index) {
      cursor = Math.max(0, Math.min(index, items.length - 1));
      items.forEach((row, i) => row.classList.toggle("highlight", i === cursor));
      trigger.setAttribute("aria-activedescendant", items[cursor].id);
      items[cursor].scrollIntoView({block:"nearest"});
    }
    function close() {
      menu.hidden = true;
      trigger.setAttribute("aria-expanded", "false");
      trigger.removeAttribute("aria-activedescendant");
    }
    function open() {
      const box = trigger.getBoundingClientRect();
      const bottom = document.querySelector(".bottom-nav")?.getBoundingClientRect().top || innerHeight;
      const below = bottom - box.bottom - 12;
      const above = box.top - 12;
      const upward = below < Math.min(244, items.length * 44 + 12) && above > below;
      menu.classList.toggle("above", upward);
      menu.style.maxHeight = Math.max(56, Math.min(244, upward ? above : below)) + "px";
      menu.hidden = false;
      trigger.setAttribute("aria-expanded", "true");
      highlight(options.findIndex(option => option.selected));
    }
    function choose(index) {
      close();
      trigger.focus({preventScroll:true});
      if (options[index].selected) return;
      select.value = options[index].value;
      select.dispatchEvent(new Event("input", {bubbles:true}));
      select.dispatchEvent(new Event("change", {bubbles:true}));
    }
    field.addEventListener("dismiss", close);
    trigger.onclick = () => menu.hidden ? open() : close();
    trigger.onkeydown = event => {
      if (event.key === "Escape" || event.key === "Tab") return close();
      if (["Enter"," "].includes(event.key) && !menu.hidden) {
        event.preventDefault();
        return choose(cursor);
      }
      if (!["ArrowDown","ArrowUp","Home","End"].includes(event.key)) return;
      event.preventDefault();
      const wasOpen = !menu.hidden;
      if (!wasOpen) open();
      if (event.key === "Home") highlight(0);
      else if (event.key === "End") highlight(items.length - 1);
      else if (wasOpen) highlight(cursor + (event.key === "ArrowDown" ? 1 : -1));
    };
    menu.onmousedown = event => event.preventDefault();
    field.addEventListener("focusout", event => {
      if (event.relatedTarget && !field.contains(event.relatedTarget)) close();
    });
    select.addEventListener("change", sync);
    select.addEventListener("invalid", event => {
      event.preventDefault();
      trigger.setAttribute("aria-invalid", "true");
      trigger.focus();
      open();
    });
    sync();
    select.hidden = true;
    field.append(trigger, menu);
    select.after(field);
    label.htmlFor = trigger.id;
  }
}
document.addEventListener("pointerdown", event => {
  for (const trigger of document.querySelectorAll('.picker [aria-expanded="true"]')) {
    if (!trigger.parentElement.contains(event.target)) trigger.parentElement.dispatchEvent(new Event("dismiss"));
  }
}, true);
setupPickers(preferences);


function showDashboardSection(section) {
  dashboard.hidden = section !== "home";
  preferences.hidden = section !== "settings";
}

function wordCount(count) {
  const forms = {one:"слово", few:"слова", many:"слов"};
  return count + " " + (forms[new Intl.PluralRules("ru").select(count)] || "слов");
}

function dashboardHero(art, title, note, action, label, badge = "") {
  return `<div class="hero-panel">
    <div class="hero-info">
      <div>${badge ? `<span class="hero-label">${escapeHtml(badge)}</span>` : ""}
        <h2>${escapeHtml(title)}</h2><p>${escapeHtml(note)}</p></div>
      <span aria-hidden="true" class="art ${art}"></span>
    </div>
    <button class="hero-action" type="button" data-go="${action}">${label}</button>
  </div>`;
}

function dashboardRow(title, note, symbol, action, url = "") {
  const element = url ? "a" : "button";
  const attrs = url ? `href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer"`
    : `type="button" data-go="${action}"`;
  return `<${element} class="quick-link" ${attrs}><span class="tile-icon ${symbol}">${dashboardIcon(symbol)}</span>
    <span><strong>${escapeHtml(title)}</strong><small>${escapeHtml(note)}</small></span>
    ${dashboardIcon("arrow")}</${element}>`;
}

function dashboardIcon(key) {
  const paths = {
    arrow: "M9 5l7 7-7 7",
    laptop: "M4 17V6q0-2 2-2h12q2 0 2 2v11M1 17h22l-2 3H3z",
    book: "M12 6Q7 2 2 4v15q5-2 10 1 5-3 10-1V4q-5-2-10 2v14",
    home: "M3 10l9-8 9 8v11H3z",
    cards: "M8 3h12q2 0 2 2v10h-4M2 9h15v12H2z",
    lessons: "M3 5h18v16H3zM7 2v6m10-6v6M3 11h18",
    user: "M7 7a5 5 0 1 1 10 0 5 5 0 1 1-10 0M3 22v-2q0-5 9-5t9 5v2",
    users: "M5 7a4 4 0 1 1 8 0 4 4 0 1 1-8 0M2 21v-2q0-5 7-5t7 5v2M16 3a4 4 0 0 1 0 8m2 3q4 1 4 6"
  };
  return paths[key] ? `<svg aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[key]}"/></svg>` : "";
}
document.querySelectorAll("[data-glyph]").forEach(el => el.insertAdjacentHTML("afterbegin", dashboardIcon(el.dataset.glyph)));
