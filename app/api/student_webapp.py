# ruff: noqa: E501
import base64
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from app.api.cabinet import CABINET_SWITCH_SCRIPT

router = APIRouter()

STATIC_DIR = Path(__file__).resolve().parents[1] / "static"
CARD_UI_SCRIPT = (STATIC_DIR / "student_card_ui.js").read_text(encoding="utf-8")


def _asset_data_uri(filename: str) -> str:
    data = (STATIC_DIR / "assets" / filename).read_bytes()
    encoded = base64.b64encode(data).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


LONDON_STUDIO_SRC = _asset_data_uri("tutorhelper-london-studio.jpg")
THEME_STYLE = (STATIC_DIR / "webapp_theme.css").read_text(encoding="utf-8")

STYLE = """
* { box-sizing: border-box; }
html { scrollbar-gutter: stable; }
body {
  margin: 0;
  min-height: 100vh;
  overflow-y: scroll;
  font-family: var(--sans);
  background: var(--page-bg);
  color: var(--text);
}
.page {
  max-width: 430px;
  min-height: 100vh;
  margin: 0 auto;
  padding: 28px 18px 92px;
  position: relative;
}
.app-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin: 0 0 16px;
  padding: 2px 0 16px;
  border-bottom: 1px solid var(--border);
}
.brand { color: var(--primary); font: 700 17px/1.2 var(--serif); letter-spacing: -.3px; }
.studio-photo {
  width: 108px;
  height: 83px;
  flex: 0 0 auto;
  display: block;
  object-fit: cover;
  object-position: center;
  border: 1px solid var(--border);
  border-radius: 12px;
}
.ui-icon {
  width: 22px;
  height: 22px;
  display: inline-block;
  flex: 0 0 auto;
  vertical-align: -5px;
  stroke: currentColor;
  fill: none;
  stroke-width: 2.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.button-icon { display: block; margin: 0 auto 5px; }
.inline-icon { width: 18px; height: 18px; vertical-align: -3px; }
.section-title {
  margin: 4px 0 0;
  font: 700 clamp(25px, 8vw, 36px)/1.05 var(--serif);
  letter-spacing: -.8px;
}
.status {
  min-height: 0;
  margin: 0;
  color: var(--muted);
  font-size: 14px;
  font-weight: 650;
}
.status:empty { display: none; }
.toolbar {
  display: none;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  margin: 0 0 14px;
}
.mode-button, .tab-active {
  background: var(--primary);
  color: #ffffff;
  border-color: transparent;
  box-shadow: 0 10px 20px rgba(118, 36, 62, 0.15);
}
.secondary-button {
  background: var(--surface);
  color: var(--muted);
  border-color: var(--border);
}
button {
  min-height: 52px;
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 12px 14px;
  font-size: 15px;
  font-family: var(--sans);
  font-weight: 650;
  cursor: pointer;
  -webkit-tap-highlight-color: transparent;
  transition: transform 120ms ease, box-shadow 120ms ease, background 120ms ease;
}
button:active { transform: translateY(1px) scale(0.99); }
button:focus-visible { outline: 3px solid var(--focus); outline-offset: 2px; }
.studying .page { padding-top: 16px; }
.studying .app-header { margin-bottom: 12px; padding-bottom: 12px; }
.studying .studio-photo { width: 80px; height: 56px; }
.study-area, .card-list { margin-top: 0; }
.card-mode-switch {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0;
  margin: 4px 0 12px;
  padding: 4px;
  border: 1px solid var(--border);
  border-radius: 16px;
  background: var(--surface-tint);
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.9);
}
.card-mode-switch button {
  height: 42px;
  min-height: 42px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 0 12px;
  border-radius: 12px;
  border: 0;
  font-size: 15px;
}
.card-mode-tab-active {
  background: var(--primary);
  color: #ffffff;
  box-shadow: 0 8px 16px rgba(118, 36, 62, 0.15);
}
.card-mode-tab { background: transparent; color: var(--muted); }
.filter-switch {
  grid-template-columns: repeat(2, max-content);
  justify-content: flex-start;
  gap: 8px;
  padding: 0;
  border: 0;
  background: transparent;
  box-shadow: none;
}
.filter-switch button {
  min-height: 38px;
  padding: 8px 13px;
  border: 1px solid var(--border);
  border-radius: 999px;
  font-size: 13px;
}
.filter-chip-active { background: var(--badge-bg); color: var(--badge-text); border-color: var(--known-border); }
.filter-chip { background: #ffffff; color: var(--muted); }
.study-meta {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 10px;
  margin: 0 0 16px;
}
.study-progress { color: var(--muted); font-size: 15px; font-weight: 650; }
.progress-track {
  height: 5px;
  margin-top: 9px;
  overflow: hidden;
  border-radius: 999px;
  background: var(--surface-tint);
}
.progress-fill {
  height: 100%;
  border-radius: inherit;
  background: var(--primary);
}
.study-new-count { color: var(--muted); font-size: 13px; font-weight: 600; white-space: nowrap; }
.study-new-count strong { margin-left: 3px; color: var(--primary); }
.flashcard {
  --flashcard-image-height: clamp(110px, 24vh, 175px);
  min-height: 232px;
  display: flex;
  flex-direction: column;
  align-items: stretch;
  justify-content: center;
  gap: 8px;
  margin: 0;
  padding: 16px 18px;
  border: 1px solid var(--border);
  border-top: 3px solid var(--primary);
  border-radius: 16px;
  background: var(--surface);
  box-shadow: var(--shadow);
  text-align: center;
  cursor: pointer;
  user-select: none;
}
.flashcard-with-image { min-height: 0; justify-content: flex-start; }
.flashcard-answer { --flashcard-image-height: clamp(90px, 18vh, 130px); }
.flashcard:focus-visible { outline: 4px solid var(--focus); outline-offset: 4px; }
.flashcard-head {
  display: grid;
  grid-template-columns: 44px minmax(0, 1fr) 44px;
  align-items: center;
  gap: 8px;
}
.flashcard-side {
  grid-column: 2;
  margin: 0;
  color: var(--primary);
  font-size: 16px;
  font-weight: 700;
}

.flashcard-main {
  margin: 0;
  color: var(--text);
  font: 700 clamp(28px, 9.5vw, 42px)/1.1 var(--serif);
  letter-spacing: -.65px;
  overflow-wrap: anywhere;
}
.flashcard-original { margin: 0; color: var(--muted); font-weight: 650; overflow-wrap: anywhere; }
.flashcard-image-wrapper {
  display: grid;
  grid-template-rows: var(--flashcard-image-height) auto;
  min-width: 0;
  overflow: hidden;
  color: var(--muted);
  font-size: 10px;
  line-height: 1.35;
  text-align: left;
}
.flashcard-image-region { position: relative; height: var(--flashcard-image-height); }
.flashcard-image {
  display: block;
  width: 100%;
  height: var(--flashcard-image-height);
  object-fit: cover;
  border: 0;
  border-radius: 16px;
  background: var(--primary-soft);
  box-shadow: inset 0 0 0 1px rgba(34, 37, 45, 0.05);
}
.flashcard-image-attribution {
  max-height: 42px;
  padding: 6px 2px 0;
  overflow-x: hidden;
  overflow-y: auto;
  overflow-wrap: anywhere;
  white-space: normal;
  user-select: text;
  color: var(--muted);
}
.flashcard-image-attribution a { color: var(--primary-soft-text); }
.flashcard-image-placeholder {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 16px;
  background: var(--primary-soft);
  color: var(--primary-soft-text);
  font-size: 14px;
  font-weight: 650;
  text-align: center;
}
.flashcard-image-placeholder[hidden], .flashcard-image-failed .flashcard-image { display: none; }
.flashcard-extra {
  margin: 0;
  color: var(--muted);
  font-size: 15px;
  line-height: 1.45;
  font-weight: 650;
}
.flashcard-sentence {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  margin-top: 2px;
  color: var(--text);
  font-size: 20px;
  line-height: 1.28;
  font-weight: 650;
}
.actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; justify-content: center; }
.study-actions {
  position: sticky;
  bottom: calc(85px + env(safe-area-inset-bottom));
  z-index: 5;
  display: grid;
  grid-template-columns: 1fr 1fr;
  margin-top: 8px;
  padding: 6px 0;
  align-items: stretch;
  background: var(--page-bg);
}
.study-actions .study-reveal { grid-column: 1 / -1; color: #fff; background: var(--primary); }
.study-actions button {
  min-height: 52px;
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: center;
  gap: 7px;
  border-radius: 16px;
  line-height: 1.12;
}
.study-actions small { display: block; color: rgba(80,72,95,0.70); font-size: 12px; font-weight: 650; }
.learning { background: var(--learning-bg); color: var(--learning-text); border-color: var(--learning-border); }
.known { background: var(--known-bg); color: var(--known-text); border-color: var(--known-border); }
.study-actions button:disabled {
  opacity: 0.58;
  cursor: default;
  transform: none;
}
.study-actions button:disabled:active { transform: none; }
.card-list { margin-top: 18px; }
.list-card, .homework-card, .summary-card, .section-card {
  margin: 10px 0;
  padding: 16px;
  border: 1px solid var(--border);
  border-radius: 15px;
  background: var(--surface);
  box-shadow: 0 4px 14px rgba(34, 37, 45, 0.04);
  color: var(--text);
}
.list-card {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 12px;
  align-items: center;
}
.list-card strong { display: block; margin-bottom: 5px; font-size: 19px; letter-spacing: -0.2px; }
.list-card p { margin: 3px 0 0; color: var(--muted); line-height: 1.35; }
.list-card .actions { margin: 0; justify-content: flex-end; }
.list-card button { min-height: 42px; padding: 9px 12px; border-radius: 12px; font-size: 13px; }
.summary-grid { display: grid; grid-template-columns: 1fr; gap: 10px; margin: 14px 0; }
.summary-card h2, .section-card h2 { margin: 0 0 12px; font: 700 24px/1.15 var(--serif); }
.summary-line { display: flex; justify-content: space-between; align-items: baseline; gap: 8px;
  margin: 0; padding: 9px 0; color: var(--muted); border-bottom: 1px solid var(--border); }
.summary-line:last-child { border-bottom: 0; }
.summary-value { font: 700 24px/1.15 var(--serif); color: var(--primary); }
.homework-card { border-top: 3px solid var(--primary); }
.homework-card h2 { margin: 0 0 8px; font: 700 24px/1.15 var(--serif); }
.homework-date { margin: 0 0 14px; color: var(--muted); font-weight: 650; }
.homework-block { margin: 14px 0; }
.homework-block h3 { margin: 0 0 7px; font-size: 16px; }
.homework-block p { margin: 0; color: var(--muted); line-height: 1.48; white-space: pre-wrap; }
.homework-list { margin: 8px 0 0; padding: 0; list-style: none; }
.homework-list li { margin: 8px 0; color: var(--text); font-weight: 550; }
.homework-list li::before { content: "•"; margin-right: 8px; color: var(--primary); font-weight: 700; }
.homework-actions { justify-content: flex-start; }
.homework-actions .known { background: var(--primary); color: #fff; border-color: var(--primary); min-height: 44px; }
.edvibe-homework-link { display: inline-flex; align-items: center; justify-content: center; text-align: center;
  min-height: 44px; padding: 10px 14px; border-radius: 12px; background: var(--primary); color: #fff;
  font-weight: 650; text-decoration: none; }
.edvibe-homework-link:focus-visible { outline: 3px solid var(--focus); outline-offset: 2px; }
.homework-previous { border-top: 1px solid var(--border); }

.homework-history { margin: 24px 0 12px; }
.homework-history h2 { margin: 0 0 10px; font: 700 24px/1.15 var(--serif); }
.homework-history-list { display: grid; gap: 8px; }
.homework-history-list button {
  display: grid; gap: 4px; width: 100%; padding: 12px 14px; text-align: left;
  border: 1px solid var(--border); border-radius: 12px; background: var(--surface); color: var(--text);
  box-shadow: none;
}
.homework-history-list button span {
  overflow: hidden; color: var(--muted); font-size: 13px; font-weight: 400;
  text-overflow: ellipsis; white-space: nowrap;
}
.homework-history .actions { justify-content: flex-start; }
.empty {
  padding: 20px;
  border: 1px solid var(--border);
  border-radius: 20px;
  background: var(--surface-tint);
  color: var(--muted);
  font-weight: 650;
}
.error { padding: 14px; border-radius: 16px; background: var(--error-bg); color: var(--error-text); }
.bottom-nav {
  position: fixed;
  left: 50%;
  bottom: 0;
  z-index: 20;
  width: min(430px, 100%);
  transform: translateX(-50%);
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 2px;
  padding: 12px 18px calc(12px + env(safe-area-inset-bottom));
  border: 1px solid var(--border);
  border-bottom: 0;
  border-radius: 18px 18px 0 0;
  background: var(--nav-bg);
  box-shadow: 0 -8px 24px rgba(34, 37, 45, 0.08);
  backdrop-filter: blur(14px);
}
.bottom-nav button {
  min-height: 56px;
  padding: 7px 4px;
  border: 0;
  border-radius: 16px;
  background: transparent;
  color: var(--muted);
  box-shadow: none;
  font-size: 12px;
}
.bottom-nav .tab-active {
  background: var(--primary-soft);
  color: var(--primary);
  box-shadow: none;
}
.nav-icon { display: block; margin-bottom: 3px; line-height: 1; }
.nav-icon .ui-icon { width: 25px; height: 25px; }
.hidden { display: none; }
@media (max-width: 360px) {
  .page { padding-left: 12px; padding-right: 12px; }
  .studio-photo { width: 88px; height: 72px; }
  .section-title { font-size: 25px; }
  .toolbar button { font-size: 13px; padding: 10px 8px; }
  .flashcard { padding-left: 15px; padding-right: 15px; }
}
"""

SCRIPT = """
const tg = window.Telegram && window.Telegram.WebApp;
if (tg) {
  tg.ready();
  tg.expand();
}
const initData = tg?.initData || "";
const statusEl = document.getElementById("status");
const studyEl = document.getElementById("study");
const statsEl = document.getElementById("stats");
const homeworkEl = document.getElementById("homework");
const navButtons = Array.from(document.querySelectorAll("button[data-section]"));

let allCards = [];
const homeworkItems = [];
let homeworkLoaded = false;
let homeworkRequest = null;
let homeworkError = false;
let homeworkMissing = false;
let nextHomeworkPage = null;
let selectedHomework = null;
let cardsLoaded = false;
let cardsError = false;
let studyCards = [];
let currentIndex = 0;
let isFlipped = false;
let currentSection = "homework";
let currentCardMode = "study";
let listFilter = "learning";
let lessonScope = null;
const homeworkLessonParam = Number(new URLSearchParams(window.location.search).get("lesson"));
let linkedHomeworkId = Number.isSafeInteger(homeworkLessonParam) && homeworkLessonParam > 0
  ? homeworkLessonParam : null;

function setStatus(text) {
  statusEl.textContent = text;
}

function headers() {
  return {
    "content-type": "application/json",
    "x-telegram-init-data": initData,
  };
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { ...headers(), ...(options.headers || {}) },
  });
  if (!response.ok) {
    const error = new Error(response.status === 401 || response.status === 403
      ? "Откройте кабинет заново через Telegram." : "Не удалось загрузить данные. Попробуйте ещё раз.");
    error.status = response.status;
    throw error;
  }
  return response.json();
}

function getStudyCards() {
  return scopedCards().filter((card) => card.status !== "known");
}

function scopedCards() {
  return lessonScope === null ? allCards : allCards.filter(card => card.lesson_id === lessonScope);
}

function cardsByStatus(status) {
  return allCards.filter((card) => card.status === status);
}

function currentCard() {
  return studyCards[currentIndex];
}

function countByStatus(status) {
  return cardsByStatus(status).length;
}

function hideSections() {
  studyEl.classList.add("hidden");
  statsEl.classList.add("hidden");
  homeworkEl.classList.add("hidden");
}

function sectionClasses(button, isActive) {
  if (button.closest(".bottom-nav")) {
    const navMode = button.dataset.cardMode;
    const cardNavActive = currentSection === "cards" && navMode && currentCardMode === navMode;
    const sectionNavActive = currentSection !== "cards" && isActive;
    return (cardNavActive || sectionNavActive) ? "tab-active" : "secondary-button";
  }
  return isActive ? "tab-active" : "secondary-button";
}

function setActiveSection(section) {
  currentSection = section;
  document.body.classList.toggle("studying", section === "cards");
  navButtons.forEach((button) => {
    const isActive = button.dataset.section === section;
    button.className = sectionClasses(button, isActive);
  });
}

function iconSvg(name) {
  const icons = {
    cards: '<rect x="5" y="4" width="14" height="16" rx="3"></rect><path d="M9 9h6"></path><path d="M9 13h6"></path><path d="M12 17l2-2 2 2"></path>',
    homework: '<path d="M6 19h12"></path><path d="M7 15.5 16.5 6 20 9.5 10.5 19 6 20z"></path><path d="M14.5 8 18 11.5"></path>',
    stats: '<path d="M5 19V12"></path><path d="M12 19V5"></path><path d="M19 19V9"></path><path d="M4 19h16"></path>',
    learn: '<path d="M4 8 12 4l8 4-8 4z"></path><path d="M7 10.5V15c2.5 2 7.5 2 10 0v-4.5"></path><path d="M20 8v5"></path>',
    list: '<path d="M9 6h11"></path><path d="M9 12h11"></path><path d="M9 18h11"></path><path d="M4 6h.01"></path><path d="M4 12h.01"></path><path d="M4 18h.01"></path>',
    words: '<path d="M5 5h10a4 4 0 0 1 4 4v10H9a4 4 0 0 0-4 4z"></path><path d="M5 5v18"></path><path d="M9 9h6"></path><path d="M9 13h5"></path>',
    spark: '<path d="M12 3l1.6 5.1L19 10l-5.4 1.9L12 17l-1.6-5.1L5 10l5.4-1.9z"></path>',
  };
  return `<svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true">${icons[name] || ""}</svg>`;
}

function cardModeSwitch() {
  const studyClass = currentCardMode === "study" ? "card-mode-tab-active" : "card-mode-tab";
  const listClass = currentCardMode === "list" ? "card-mode-tab-active" : "card-mode-tab";
  const scope = lessonScope === null ? "" : `<div class="actions">
    <span class="study-progress">Слова урока</span><button type="button" class="secondary-button"
    data-clear-lesson>Все слова</button></div>`;
  return `${scope}
    <div class="card-mode-switch" aria-label="Режим карточек">
      <button type="button" class="${studyClass}" data-card-mode="study">${iconSvg("learn")} Учить</button>
      <button type="button" class="${listClass}" data-card-mode="list">${iconSvg("list")} Список</button>
    </div>`;
}

function renderStats() {
  hideSections();
  setActiveSection("stats");
  statsEl.classList.remove("hidden");
  if (!cardsLoaded) {
    statsEl.innerHTML = cardsLoadingTemplate();
    return;
  }

  const total = allCards.length;
  const known = countByStatus("known");
  const learning = countByStatus("learning");
  const newCount = countByStatus("new");
  const leftToStudy = total - known;
  const knownPercent = total ? Math.round((known / total) * 100) : 0;

  statsEl.innerHTML = `
    <section class="summary-grid" aria-label="Прогресс ученика">
      <article class="summary-card">
        <h2>Словарный запас</h2>
        <p class="summary-line">Знаю <span class="summary-value">${known}</span></p>
        <p class="summary-line">Повторить <span class="summary-value">${learning}</span></p>
        <p class="summary-line">Новые <span class="summary-value">${newCount}</span></p>
        <p class="summary-line">Всего слов: <span class="summary-value">${total}</span></p>
        <p class="summary-line">Осталось учить: <span class="summary-value">${leftToStudy}</span></p>
        <p class="summary-line">Выучено: <span class="summary-value">${knownPercent}%</span></p>
      </article>
    </section>`;
  setStatus("");
}

function studyProgressPercent() {
  if (!studyCards.length) return 0;
  return Math.max(6, Math.round(((currentIndex + 1) / studyCards.length) * 100));
}

function renderStudyCard() {
  hideSections();
  setActiveSection("cards");
  studyEl.classList.remove("hidden");
  if (!cardsLoaded) {
    studyEl.innerHTML = cardsLoadingTemplate();
    return;
  }
  studyCards = getStudyCards();

  if (!studyCards.length) {
    const text = scopedCards().length ? "Все слова уже в категории «Знаю»" : "Здесь пока нет слов для тренировки.";
    studyEl.innerHTML = `${cardModeSwitch()}<div class="empty">${text}</div>`;
    setStatus("");
    return;
  }

  if (currentIndex >= studyCards.length) {
    currentIndex = 0;
  }
  const card = currentCard();
  const image = imageBlock(card);
  const flashcardClass = ["flashcard", image && "flashcard-with-image", isFlipped && "flashcard-answer"].filter(Boolean).join(" ");
  const sideLabel = isFlipped ? "Перевод" : "English";
  const mainText = isFlipped ? card.translation_ru : card.term;
  const sentence = isFlipped
    ? [card.definition_en, card.example_sentence].filter(Boolean).map(escapeHtml).join("<br>")
    : escapeHtml(card.example_sentence);
  const sentenceBlock = sentence
    ? `<div class="flashcard-sentence"><p class="flashcard-extra" lang="en">${sentence}</p></div>` : "";
  const actions = isFlipped
    ? `<button class="learning" data-study-progress="learning">${iconSvg("learn")} Ещё учу</button>
       <button class="known" data-study-progress="known">${iconSvg("spark")} Знаю</button>`
    : '<button type="button" class="study-reveal" data-show-translation>Показать перевод</button>';

  const newCount = scopedCards().filter(card => card.status === "new").length;
  const newWords = newCount ? `<span class="study-new-count">Новых слов <strong>${newCount}</strong></span>` : "";

  studyEl.innerHTML = `
    ${cardModeSwitch()}
    <div class="study-meta">
      <div class="study-progress">
        Карточка ${currentIndex + 1} из ${studyCards.length}
        <div class="progress-track" aria-hidden="true">
          <div class="progress-fill" style="width:${studyProgressPercent()}%"></div>
        </div>
      </div>
      ${newWords}
    </div>
    <article class="${flashcardClass}" data-flashcard data-card-id="${card.id}" role="button" tabindex="0"
             aria-pressed="${isFlipped}" aria-label="${escapeHtml(`${sideLabel}. ${mainText}. Перевернуть карточку`)}">
      <div class="flashcard-head">
        <p class="flashcard-side">${sideLabel}</p>
      </div>
      ${isFlipped ? `<p class="flashcard-original" lang="en">${escapeHtml(card.term)}</p>` : ""}
      <p class="flashcard-main" lang="${isFlipped ? "ru" : "en"}">${escapeHtml(mainText)}</p>
      ${isFlipped ? sentenceBlock : ""}
      ${image}
      ${isFlipped ? "" : sentenceBlock}
    </article>
    <div class="actions study-actions">${actions}</div>
    `;
  setStatus("");
}

function flipCard() {
  isFlipped = !isFlipped;
  renderStudyCard();
}

function listFilterSwitch() {
  const learningClass = listFilter === "learning" ? "filter-chip-active" : "filter-chip";
  const knownClass = listFilter === "known" ? "filter-chip-active" : "filter-chip";
  return `
    <div class="card-mode-switch filter-switch" aria-label="Фильтр списка">
      <button type="button" class="${learningClass}" data-list-filter="learning">${iconSvg("words")} Учу</button>
      <button type="button" class="${knownClass}" data-list-filter="known">${iconSvg("spark")} Знаю</button>
    </div>`;
}

function getFilteredListCards() {
  return scopedCards().filter(card => (card.status === "known") === (listFilter === "known"));
}

function cardListTemplate(card) {
  const action = card.status === "known"
    ? '<button class="learning" data-list-progress="learning">Повторять</button>'
    : '<button class="known" data-list-progress="known">Знаю</button>';
  return `
    <article class="list-card" data-card-id="${card.id}">
      <div>
        <strong>${escapeHtml(card.term)}</strong>
        <p>${escapeHtml(card.translation_ru)}</p>
        ${card.example_sentence ? `<p>${escapeHtml(card.example_sentence)}</p>` : ""}
      </div>
      <div class="actions">${action}</div>
    </article>`;
}

function renderCardList() {
  hideSections();
  setActiveSection("cards");
  studyEl.classList.remove("hidden");
  if (!cardsLoaded) {
    studyEl.innerHTML = cardsLoadingTemplate();
    return;
  }
  const cards = getFilteredListCards();
  const listHtml = cards.length
    ? cards.map((card) => cardListTemplate(card)).join("")
    : '<div class="empty">Слов пока нет.</div>';
  studyEl.innerHTML = `
    ${cardModeSwitch()}
    ${listFilterSwitch()}
    <div class="study-progress">Слов: ${cards.length}</div>
    <div class="card-list">${listHtml}</div>`;
  setStatus("");
}

function homeworkCardTemplate(item) {
  const title = item.slot === "current" ? "Текущее ДЗ"
    : item.slot === "previous" ? "Предыдущее ДЗ" : "Домашка к уроку";
  const cardClass = item.slot === "current" ? "homework-card" : "homework-card homework-previous";
  const edvibeUrl = safeHttpsUrl(item.edvibe_url);
  const homeworkList = item.homework_items.length
    ? `<ul class="homework-list">${item.homework_items.map(entry => `<li>${escapeHtml(entry)}</li>`).join("")}</ul>`
    : "";
  const edvibeLink = edvibeUrl
    ? `<div class="actions homework-actions"><a class="edvibe-homework-link" href="${escapeHtml(edvibeUrl)}"
        target="_blank" rel="noopener noreferrer">Открыть задание в Edvibe</a></div>`
    : "";
  const lessonId = item.lesson_id;
  const lessonCardCount = allCards.filter(card => card.lesson_id === lessonId).length;
  const cardsButton = Number.isSafeInteger(lessonId) && lessonId > 0 && (lessonCardCount || item.new_cards_count)
    ? `<div class="actions homework-actions">
         <button type="button" class="known" data-homework-lesson="${lessonId}">Учить слова урока</button>
       </div>`
    : "";
  const summaryBlock = item.summary_text
    ? `<div class="homework-block"><h3>${iconSvg("spark")} Тема</h3><p>${escapeHtml(item.summary_text)}</p></div>`
    : "";
  const winsBlock = item.wins_text
    ? `<div class="homework-block"><h3>${iconSvg("spark")} Что получилось</h3><p>${escapeHtml(item.wins_text)}</p></div>`
    : "";
  const focusBlock = item.focus_text
    ? `<div class="homework-block"><h3>${iconSvg("words")} Что повторить</h3><p>${escapeHtml(item.focus_text)}</p></div>`
    : "";
  return `
    <article class="${cardClass}">
      <h2>${title}</h2>
      <p class="homework-date">${escapeHtml(item.lesson_date_label)}</p>
      ${summaryBlock}
      ${focusBlock}
      ${winsBlock}
      ${homeworkList || edvibeLink ? `<div class="homework-block"><h3>${iconSvg("homework")} Домашка</h3>
        ${homeworkList}${edvibeLink}</div>` : ""}
      ${cardsButton}
      ${summaryBlock || winsBlock || focusBlock || homeworkList || edvibeLink || cardsButton
        ? "" : '<p class="homework-block">К этому уроку пока нет материалов.</p>'}
    </article>`;
}

function homeworkHistoryTemplate() {
  const current = homeworkItems.find(item => item.slot === "current");
  const past = homeworkItems.map((item, index) => {
    if (item.slot === "current") return "";
    const summary = item.summary_text || item.homework_items[0];
    return `<button type="button" data-open-homework="${index}">
      <strong>${escapeHtml(item.lesson_date_label)}</strong>
      ${summary ? `<span>${escapeHtml(summary)}</span>` : ""}
    </button>`;
  }).join("");
  const more = nextHomeworkPage ? `<div class="actions">
    <button type="button" class="secondary-button" data-more-homework ${homeworkRequest ? "disabled" : ""}>
      ${homeworkError ? "Попробовать ещё раз" : "Показать ещё"}</button></div>` : "";
  const error = homeworkError ? '<p class="error" role="status">Не удалось загрузить ещё задания.</p>' : "";
  const history = past || more ? `<section class="homework-history">
    <h2>Прошлые уроки</h2><div class="homework-history-list">${past}</div>${error}${more}</section>` : "";
  return (current ? homeworkCardTemplate(current) : "") + history;
}

function renderHomework() {
  hideSections();
  setActiveSection("homework");
  homeworkEl.classList.remove("hidden");
  setStatus("");
  const back = '<button type="button" class="secondary-button" data-all-homework>Все домашние задания</button>';
  if (selectedHomework) {
    homeworkEl.innerHTML = back + homeworkCardTemplate(selectedHomework);
    return;
  }
  if (homeworkMissing) {
    homeworkEl.innerHTML = back + '<div class="empty">Это задание больше недоступно.</div>';
    return;
  }
  if (linkedHomeworkId || !homeworkLoaded) {
    if (homeworkError) {
      homeworkEl.innerHTML = '<div class="error">Не удалось загрузить домашку.</div><div class="actions">'
        + '<button type="button" class="secondary-button" data-retry-homework>Попробовать ещё раз</button></div>';
      return;
    }
    homeworkEl.innerHTML = '<div class="status">Загружаю домашку…</div>';
    loadHomework();
    return;
  }
  homeworkEl.innerHTML = homeworkItems.length ? homeworkHistoryTemplate()
    : '<div class="empty">Пока домашки нет. После урока преподаватель отправит её сюда.</div>';
}

async function loadHomework() {
  if (homeworkRequest) return;
  if (!initData) {
    homeworkEl.innerHTML = '<div class="error">Откройте домашку через кнопку в Telegram-боте.</div>';
    return;
  }
  const path = linkedHomeworkId ? `/api/student/homework/${linkedHomeworkId}`
    : `/api/student/homework/history${nextHomeworkPage ? `?before_id=${nextHomeworkPage}` : ""}`;
  homeworkError = false;
  homeworkRequest = api(path);
  try {
    const data = await homeworkRequest;
    if (linkedHomeworkId) {
      selectedHomework = data;
    } else {
      homeworkItems.push(...data.items);
      nextHomeworkPage = data.next_before_id;
      homeworkLoaded = true;
    }
  } catch (error) {
    homeworkMissing = Boolean(linkedHomeworkId && error.status === 404);
    homeworkError = !homeworkMissing;
  } finally {
    homeworkRequest = null;
  }
  if (currentSection === "homework") renderHomework();
}

function cardsLoadingTemplate() {
  if (!initData) return '<div class="error">Откройте слова через кнопку в Telegram-боте.</div>';
  if (!cardsError) return '<div class="empty">Загружаю слова…</div>';
  return '<div class="error">Не удалось загрузить слова.</div>'
    + '<button type="button" class="secondary-button" data-retry-cards>Попробовать ещё раз</button>';
}

function renderCurrentSection() {
  if (currentSection === "stats") {
    renderStats();
    return;
  }
  if (currentSection === "homework") {
    renderHomework();
    return;
  }
  if (currentCardMode === "list") {
    renderCardList();
    return;
  }
  renderStudyCard();
}

async function updateProgress(cardId, progress) {
  const result = await api(`/api/student/cards/${cardId}/progress`, {
    method: "POST",
    body: JSON.stringify({ status: progress }),
  });
  allCards = allCards.map((card) => (card.id === Number(cardId) ? { ...card, status: result.status } : card));
  if (currentSection !== "cards") return;
  if (currentCardMode === "list") {
    renderCardList();
    return;
  }
  if (progress === "known") {
    studyCards = getStudyCards();
  } else {
    currentIndex += 1;
  }
  isFlipped = false;
  renderStudyCard();
}

async function loadCards() {
  if (!initData) return;
  cardsError = false;
  try {
    const data = await api("/api/student/cards");
    allCards = data.cards;
    cardsLoaded = true;
    currentIndex = 0;
    isFlipped = false;
  } catch (_) {
    cardsError = true;
  }
  renderCurrentSection();
}

studyEl.addEventListener("click", async (event) => {
  if (event.target.closest("[data-retry-cards]")) {
    loadCards();
    return;
  }
  if (event.target.closest("[data-clear-lesson]")) {
    lessonScope = null;
    currentIndex = 0;
    isFlipped = false;
    renderCurrentSection();
    return;
  }
  const modeButton = event.target.closest("button[data-card-mode]");
  if (modeButton) {
    currentCardMode = modeButton.dataset.cardMode;
    currentIndex = 0;
    isFlipped = false;
    renderCurrentSection();
    return;
  }

  const filterButton = event.target.closest("button[data-list-filter]");
  if (filterButton) {
    listFilter = filterButton.dataset.listFilter;
    renderCardList();
    return;
  }

  const listButton = event.target.closest("button[data-list-progress]");
  if (listButton) {
    const cardEl = listButton.closest("[data-card-id]");
    listButton.disabled = true;
    try {
      await updateProgress(cardEl.dataset.cardId, listButton.dataset.listProgress);
    } catch (error) {
      setStatus(`Ошибка: ${error.message}`);
      listButton.disabled = false;
    }
    return;
  }

  if (event.target.closest("[data-show-translation]")) {
    flipCard();
    if (event.detail === 0) studyEl.querySelector("[data-flashcard]")?.focus({ preventScroll: true });
    return;
  }
  const progressButton = event.target.closest("button[data-study-progress]");
  if (progressButton) {
    const card = currentCard();
    if (!card) return;
    const buttons = studyEl.querySelectorAll("button[data-study-progress]");
    if (Array.from(buttons).some(button => button.disabled)) return;
    buttons.forEach(button => { button.disabled = true; });
    try {
      await updateProgress(card.id, progressButton.dataset.studyProgress);
      if (event.detail === 0) studyEl.querySelector("[data-show-translation]")?.focus({ preventScroll: true });
    } catch (error) {
      setStatus(`Ошибка: ${error.message}`);
      buttons.forEach(button => { button.disabled = false; });
    }
    return;
  }
  handleFlashcardActivation(event, flipCard);
});

studyEl.addEventListener("keydown", (event) => {
  handleFlashcardActivation(event, flipCard);
});

statsEl.addEventListener("click", event => {
  if (event.target.closest("[data-retry-cards]")) loadCards();
});

homeworkEl.addEventListener("click", (event) => {
  if (event.target.closest("[data-retry-homework]")) {
    homeworkError = false;
    renderHomework();
    return;
  }
  if (event.target.closest("[data-all-homework]")) {
    if (linkedHomeworkId) {
      const url = new URL(window.location.href);
      url.searchParams.delete("lesson");
      window.history.replaceState(null, "", url);
    }
    linkedHomeworkId = null;
    selectedHomework = null;
    homeworkMissing = false;
    renderHomework();
    return;
  }
  const more = event.target.closest("[data-more-homework]");
  if (more) {
    more.disabled = true;
    loadHomework();
    return;
  }
  const lesson = event.target.closest("[data-open-homework]");
  if (lesson) {
    selectedHomework = homeworkItems[Number(lesson.dataset.openHomework)];
    renderHomework();
    homeworkEl.scrollIntoView({ block: "start" });
    return;
  }
  const button = event.target.closest("button[data-homework-lesson]");
  if (!button) return;
  lessonScope = Number(button.dataset.homeworkLesson);
  currentSection = "cards";
  currentCardMode = "study";
  listFilter = "learning";
  currentIndex = 0;
  isFlipped = false;
  renderCurrentSection();
});

navButtons.forEach((button) => {
  button.addEventListener("click", () => {
    currentIndex = 0;
    isFlipped = false;
    currentSection = button.dataset.section;
    if (currentSection === "cards") {
      lessonScope = null;
      currentCardMode = button.dataset.cardMode || "study";
    }
    renderCurrentSection();
  });
});

renderCurrentSection();
loadCards();
"""


def _page() -> str:
    return f"""<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#f5efe5">
  <title>TutorHelper — мои занятия</title>
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <style>{THEME_STYLE}
{STYLE}</style>
</head>
<body>
  <main class="page">
    <header class="app-header">
      <div>
        <span class="brand">TutorHelper</span>
        <h1 class="section-title">Мои занятия</h1>
      </div>
      <img class="studio-photo" src="{LONDON_STUDIO_SRC}" alt="" width="108" height="83">
    </header>
    <button type="button" class="cabinet-switch" data-cabinet-switch="student" hidden>В кабинет преподавателя</button>
    <div class="toolbar" aria-label="Разделы ученика">
      <button type="button" data-section="cards" class="mode-button">
        <svg class="ui-icon button-icon" viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="4" width="14" height="16" rx="3"></rect><path d="M9 9h6"></path><path d="M9 13h6"></path><path d="M12 17l2-2 2 2"></path></svg>
        Карточки
      </button>
      <button type="button" data-section="homework" class="secondary-button">
        <svg class="ui-icon button-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 19h12"></path><path d="M7 15.5 16.5 6 20 9.5 10.5 19 6 20z"></path><path d="M14.5 8 18 11.5"></path></svg>
        Домашка
      </button>
      <button type="button" data-section="stats" class="secondary-button">
        <svg class="ui-icon button-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 19V12"></path><path d="M12 19V5"></path><path d="M19 19V9"></path><path d="M4 19h16"></path></svg>
        Статистика
      </button>
    </div>
    <div id="status" class="status">Загрузка...</div>
    <section id="study" class="study-area"></section>
    <section id="homework" class="card-list hidden"></section>
    <section id="stats" class="card-list hidden"></section>
  </main>
  <nav class="bottom-nav" aria-label="Нижняя навигация">
    <button type="button" data-section="homework" class="tab-active">
      <span class="nav-icon">
        <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 19h12"></path><path d="M7 15.5 16.5 6 20 9.5 10.5 19 6 20z"></path><path d="M14.5 8 18 11.5"></path></svg>
      </span>
      Домашка
    </button>
    <button type="button" data-section="cards" data-card-mode="study" class="secondary-button">
      <span class="nav-icon">
        <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5h10a4 4 0 0 1 4 4v10H9a4 4 0 0 0-4 4z"></path><path d="M5 5v18"></path><path d="M9 9h6"></path><path d="M9 13h5"></path></svg>
      </span>
      Мои слова
    </button>
    <button type="button" data-section="stats" class="secondary-button">
      <span class="nav-icon">
        <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 19V12"></path><path d="M12 19V5"></path><path d="M19 19V9"></path><path d="M4 19h16"></path></svg>
      </span>
      Прогресс
    </button>
  </nav>
  <script>{CARD_UI_SCRIPT}</script>
  <script>{SCRIPT}</script>
  <script>{CABINET_SWITCH_SCRIPT}</script>
</body>
</html>"""


@router.head("/student/cards", response_class=HTMLResponse)
def student_cards_webapp_head() -> str:
    return ""


@router.get("/student/cards", response_class=HTMLResponse)
def student_cards_webapp() -> str:
    return _page()
