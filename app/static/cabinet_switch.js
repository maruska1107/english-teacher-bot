(() => {
  const button = document.querySelector("[data-cabinet-switch]");
  const app = window.Telegram?.WebApp;
  if (!button || !app?.initData) return;

  const role = button.dataset.cabinetSwitch;
  const target = role === "teacher" ? "/student/cards" : "/teacher/cards";
  fetch(`/api/cabinet/destination?switch_from=${role}`, {
    cache: "no-store",
    headers: { "x-telegram-init-data": app.initData },
  }).then(async response => {
    if (!response.ok || (await response.json()).path !== target) return;
    button.addEventListener("click", () => {
      const params = new URLSearchParams(window.location.hash.slice(1));
      params.set("tgWebAppData", app.initData);
      window.location.replace(target + "#" + params.toString());
    });
    button.hidden = false;
  }).catch(() => {
    // The active cabinet still works when the switch lookup fails.
  });
})();
