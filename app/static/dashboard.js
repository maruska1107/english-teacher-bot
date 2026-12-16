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
