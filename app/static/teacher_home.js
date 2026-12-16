async function renderTeacherHome() {
  setActiveMainSection("home");
  const version = mainRequestVersion;
  dashboard.innerHTML = "<h1>Мои уроки</h1>";
  if (!initData) return setStatus("Откройте кабинет через кнопку в Telegram-боте");
  setStatus("Загружаю уроки…");
  const [history, roster] = await Promise.allSettled([
    api("/api/teacher/lesson-reviews/history"), api("/api/teacher/card-profiles")
  ]);
  if (version !== mainRequestVersion) return;
  setStatus("");
  profiles = roster.value?.profiles || [];
  const lessons = history.value?.lessons || [];
  const lesson = lessons.find(item => item.status === "review") || lessons[0];
  const groups = profiles.filter(item => item.profile_type === "group");
  const entries = groups.length ? groups : profiles;
  const studentForms = { one: "ученик", few: "ученика", many: "учеников" };
  const groupSize = n => n + " " + studentForms[new Intl.PluralRules("ru").select(n)];
  const rows = entries.slice(0, 3).map((item, index) => dashboardRow(
    item.name, groups.length ? groupSize(item.member_count ?? 0) : wordCount(item.published_card_count), "abstract-" + index, "profile-" + item.id
  )).join("");
  const add = groups.length || !profiles.length ? "Добавить группу" : "Добавить ученика";
  let hero;
  if (lesson) {
    const date = new Date(lesson.lesson_at).toLocaleDateString("ru-RU", {day:"numeric", month:"long"}).replace(" ", "\u00a0");
    const review = lesson.status === "review";
    hero = dashboardHero("notebook", lesson.profile_name || "Урок в Zoom", date,
      "lesson-" + lesson.lesson_id, review ? "Проверить урок" : "Открыть урок", lessonPhases[lesson.status].label);
  } else {
    hero = dashboardHero("notebook", history.reason ? "Уроки недоступны" : "Первый урок",
      history.reason ? "Проверьте соединение" : "Как настроить Zoom",
      history.reason ? "retry" : "guide", history.reason ? "Повторить" : "Открыть инструкцию");
  }
  dashboard.innerHTML = `<h1>Мои уроки</h1>${hero}
    <h2 class="group-title">${groups.length ? "Мои группы" : "Мои ученики"}</h2>
    ${roster.reason ? '<button class="outline-action" data-go="retry">Загрузить учеников ещё раз</button>' : rows}
    ${entries.length > 3 || !entries.length || profiles.length > entries.length
      ? '<button class="outline-action" data-go="everyone">Ученики и группы</button>' : ""}
    <button class="outline-action" data-go="${groups.length || !profiles.length ? "group" : "individual"}">＋ ${add}</button>`;
  if (!lesson || !["review","sent"].includes(lesson.status)) return;
  // Only the detail response includes the topic. The lesson stays usable if this read fails.
  try {
    const detail = await api("/api/teacher/lesson-reviews/" + lesson.lesson_id);
    if (version !== mainRequestVersion || !detail.summary_text?.trim()) return;
    const heading = dashboard.querySelector(".hero-info h2");
    heading.nextElementSibling.textContent = [lesson.profile_name, heading.nextElementSibling.textContent].filter(Boolean).join(" ·\u00a0");
    heading.textContent = detail.summary_text;
  } catch { /* keep the profile name and date */ }
}

dashboard.addEventListener("click", event => {
  const action = event.target.closest("[data-go]")?.dataset.go;
  if (!action) return;
  if (action === "retry") return renderTeacherHome();
  if (action === "guide") return renderHelp();
  if (action.startsWith("lesson-")) return openLesson(Number(action.slice(7)));
  if (action === "everyone") return topTabsEl.querySelector('[data-main-section="profiles"]').click();
  setActiveMainSection("profiles");
  if (action.startsWith("profile-")) return openProfile(Number(action.slice(8)));
  profileFormOpen = true;
  profileFormType = action;
  profileDraft = { individual: "", group: "", members: "" };
  createdProfileInvites = [];
  renderProfiles();
});
