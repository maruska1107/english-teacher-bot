function homeLessonCard(lesson, count) {
  const date = new Date(lesson.lesson_at).toLocaleDateString("ru-RU", {day:"numeric", month:"long"}).replace(" ", "\u00a0");
  const title = lesson.title?.trim();
  const heading = title || lesson.profile_name || (lesson.meeting_id === "Файл" ? "Урок из файла" : "Урок в Zoom");
  const note = title && lesson.profile_name ? lesson.profile_name + " ·\u00a0" + date : date;
  const badge = lessonPhases[lesson.status].label + (count ? " · " + count : "");
  return dashboardHero("notebook", heading, note, "lesson-" + lesson.lesson_id,
    count ? "Проверить урок" : "Открыть урок", badge);
}

function reviewCarousel(reviews) {
  const cards = reviews.map(item => homeLessonCard(item, reviews.length)).join("");
  const dots = reviews.map((item, i) => `<button type="button" aria-current="${i === 0}"
    aria-label="Урок ${i + 1} из ${reviews.length} — ${escapeHtml(item.title || item.profile_name || "Без темы")}"></button>`).join("");
  return `<section class="review-carousel" aria-label="Уроки на проверку">
    <div class="review-track">${cards}</div>
    <div class="review-dots">${dots}</div>
  </section>`;
}

function bindReviewCarousel(track) {
  const dots = track.nextElementSibling;
  const step = () => track.children[1].offsetLeft - track.children[0].offsetLeft;
  let active = 0;
  dots.addEventListener("click", event => {
    const index = Array.prototype.indexOf.call(dots.children, event.target);
    if (index >= 0) track.scrollTo({left: index * step(), behavior: "auto"});
  });
  track.addEventListener("scroll", () => {
    const index = Math.round(track.scrollLeft / step());
    if (active === index || !dots.children[index]) return;
    dots.children[active].setAttribute("aria-current", "false");
    active = index;
    const dot = dots.children[index];
    dot.setAttribute("aria-current", "true");
    dots.scrollLeft = dot.offsetLeft - (dots.clientWidth - dot.offsetWidth) / 2;
  });
}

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
  const reviews = lessons.filter(item => item.status === "review");
  const groups = profiles.filter(item => item.profile_type === "group");
  const entries = groups.length ? groups : profiles;
  const studentForms = { one: "ученик", few: "ученика", many: "учеников" };
  const groupSize = n => n + " " + studentForms[new Intl.PluralRules("ru").select(n)];
  const rows = entries.slice(0, 3).map((item, index) => dashboardRow(
    item.name, groups.length ? groupSize(item.member_count ?? 0) : wordCount(item.published_card_count), "abstract-" + index, "profile-" + item.id
  )).join("");
  const add = groups.length || !profiles.length ? "Добавить группу" : "Добавить ученика";
  let hero;
  if (reviews.length > 1) {
    hero = reviewCarousel(reviews);
  } else if (lessons.length) {
    hero = homeLessonCard(reviews[0] || lessons[0], reviews.length);
  } else {
    hero = dashboardHero("notebook", history.reason ? "Уроки недоступны" : "Первый урок",
      history.reason ? "Проверьте соединение" : "Как настроить Zoom",
      history.reason ? "retry" : "guide", history.reason ? "Повторить" : "Открыть инструкцию");
  }
  dashboard.innerHTML = `<h1>Мои уроки</h1>${hero}
    <h2 class="group-title">${groups.length ? "Мои группы" : "Мои ученики"}</h2>
    ${roster.reason ? '<button class="outline-action" data-go="retry">Загрузить учеников ещё раз</button>' : rows}
    <button class="outline-action" data-go="${groups.length || !profiles.length ? "group" : "individual"}">＋ ${add}</button>`;
  const track = dashboard.querySelector(".review-track");
  if (track) bindReviewCarousel(track);
}

dashboard.addEventListener("click", event => {
  const action = event.target.closest("[data-go]")?.dataset.go;
  if (!action) return;
  if (action === "retry") return renderTeacherHome();
  if (action === "guide") return renderHelp();
  if (action.startsWith("lesson-")) return openLesson(Number(action.slice(7)));
  setActiveMainSection("profiles");
  if (action.startsWith("profile-")) return openProfile(Number(action.slice(8)));
  profileFormOpen = true;
  profileFormType = action;
  profileDraft = { individual: "", group: "", members: "" };
  createdProfileInvites = [];
  renderProfiles();
});
