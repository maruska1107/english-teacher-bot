function renderStudentHome() {
  hideSections();
  setActiveSection("home");
  setStatus("");
  const name = tg?.initDataUnsafe?.user?.first_name;
  const total = allCards.length;
  const known = countByStatus("known");
  const remaining = total - known;
  const latest = homeworkItems[0];
  const url = safeHttpsUrl(latest?.edvibe_url);
  let title = remaining ? wordCount(remaining) : total ? "Всё выучено!" : "Мои слова";
  let note = remaining ? "на повторение" : total ? "Можно повторить знакомые слова" : "Карточки появятся после урока";
  if (!cardsLoaded) {
    title = "Мои слова";
    note = !initData ? "Откройте кабинет в Telegram" : cardsError ? "Слова не загрузились" : "Загружаю слова…";
  }
  const action = remaining ? "study" : total ? "list" : cardsError ? "retry" : "lessons";
  const label = {study:"Начать тренировку", list:"Открыть список", retry:"Попробовать ещё раз", lessons:"Мои уроки"};
  const hint = homeworkError ? "Попробовать ещё раз" : !homeworkLoaded && initData ? "Загрузка…" : "Пока нет материалов";
  dashboard.innerHTML = `
    <h1>${name ? "Привет, " + escapeHtml(name) + "!" : "Мои занятия"}</h1>
    ${dashboardHero("headphones", title, note, action, label[action])}
    <button class="word-progress" data-go="stats" type="button">
      <strong>Мой прогресс</strong>
      <span>${total ? known + " из " + wordCount(total) : "Статистика по словам"}</span>
      <span class="meter"><i style="width:${total ? known / total * 100 : 0}%"></i></span>
    </button>
    ${dashboardRow("Домашнее задание", url ? "Открыть в Edvibe" : latest ? "К заданию" : hint, "laptop", "task", url)}
    ${dashboardRow("Последний урок", latest ? latest.summary_text || latest.lesson_date_label : hint, "book", "latest")}
  `;
  if (initData && !homeworkRequest && !homeworkLoaded && !homeworkError) loadHomework();
}

dashboard.addEventListener("click", event => {
  const action = event.target.closest("[data-go]")?.dataset.go;
  if (!action) return;
  if (action === "retry") return loadCards();
  if (action === "study" || action === "list") {
    lessonScope = null;
    currentCardMode = action;
    listFilter = action === "list" ? "known" : "learning";
    currentIndex = 0;
    isFlipped = false;
    currentSection = "cards";
  } else if (action === "stats") {
    currentSection = "stats";
  } else {
    selectedHomework = action === "lessons" ? null : homeworkItems[0];
    homeworkError = false;
    currentSection = "homework";
  }
  renderCurrentSection();
  if (action === "task") homeworkEl.querySelector(".homework-list")?.scrollIntoView({block:"center"});
});
