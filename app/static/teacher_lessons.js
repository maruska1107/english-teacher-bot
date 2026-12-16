const lessonPhases = {
  waiting: { label: 'Ждём расшифровку', help: 'Zoom ещё готовит расшифровку. Обновите урок позже.' },
  processing: { label: 'В обработке', help: 'Разбор появится здесь после обработки записи.' },
  review: { label: 'На проверку' },
  sent: { label: 'Отправлено' },
  failed: { label: 'Не обработан', help: 'Проверьте, что у встречи есть облачная запись и расшифровка в Zoom.' },
  unassigned: { label: 'Без ученика', help: 'Привяжите конференцию к ученику или группе, чтобы следующие уроки попадали в его профиль.' },
  legacy: { label: 'Статус не подтверждён', help: 'У этого старого урока нет сохранённого статуса отправки. Перед публикацией проверьте, получали ли ученики это задание.' },
};
const reviewFields = [
  ['summary_text', 'Тема'], ['focus_text', 'Разбор ошибок'],
  ['wins_text', 'Что получилось'], ['homework_items', 'Домашка'],
];
const lessonDrafts = new Map();
let lessonHistory = [];
let activeLesson = null;
let lessonFilter = null;
let lessonSearch = '';
let lessonOrigin = null;

function lessonDate(value, compact = false) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  const format = compact ? {dateStyle: 'short', timeStyle: 'short'} : {
    day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit',
  };
  return date.toLocaleString('ru-RU', format);
}

function lessonName(lesson) {
  return lesson.profile_name || `Zoom · ${lesson.meeting_id}`;
}

function lessonListTemplate(lessons) {
  if (!lessons.length) return '<div class="empty">В этом списке пока нет уроков.</div>';
  return `<div class="profile-list">${lessons.map(lesson => `
    <button type="button" class="profile-card lesson-row" data-open-lesson="${lesson.lesson_id}">
      <span class="profile-info"><strong>${escapeHtml(lesson.title?.trim() || 'Урок без темы')}</strong>
        <span>${escapeHtml(lessonName(lesson))} · ${escapeHtml(lessonDate(lesson.lesson_at, true))}</span></span>
      <span class="badge ${lesson.status === 'review' ? 'badge-new' : 'badge-muted'}">${lessonPhases[lesson.status].label}</span>
      ${icon('chevron')}
    </button>`).join('')}</div>`;
}

function selectedLessonFilter() {
  return lessonFilter ?? (lessonHistory.some(lesson => lesson.status === 'review') ? 'review' : 'all');
}

function lessonSearchText(value) {
  return value.trim().replace(/\s+/g, ' ').toLocaleLowerCase('ru').replaceAll('ё', 'е');
}

function lessonHistoryResults() {
  const filter = selectedLessonFilter();
  const query = lessonSearchText(lessonSearch);
  const lessons = lessonHistory.filter(lesson => (filter === 'all' || lesson.status === filter)
    && (!query || lessonSearchText(lesson.profile_name || '').includes(query)));
  if (query && !lessons.length) return '<div class="empty">На этой вкладке нет уроков по запросу.</div>';
  return lessonListTemplate(lessons);
}

function renderLessonHistory() {
  const pending = lessonHistory.filter(lesson => lesson.status === 'review').length;
  const selected = selectedLessonFilter();
  const filters = [['all', 'Все'], ['review', 'На проверку'], ['sent', 'Отправлены']];
  const tabs = filters.map(([filter, title]) => `<button type="button" data-lesson-filter="${filter}"
    class="${filter === selected ? 'tab-active' : ''}" aria-pressed="${filter === selected}">
    <span>${title}</span>${filter === 'review' && pending ? `<span class="lesson-filter-count">${pending}</span>` : ''}
    </button>`).join('');
  const refresh = `<button type="button" class="group-icon" data-action="refresh-lessons"
    aria-label="Обновить список уроков" title="Обновить список уроков">${icon('refresh')}</button>`;
  const search = lessonHistory.length ? `<div class="search-field">${icon('search')}
    <input type="search" name="lesson_search" aria-label="Поиск по ученику или группе"
      placeholder="Ученик или группа" value="${escapeHtml(lessonSearch)}" autocomplete="off"></div>` : '';
  reviewsEl.innerHTML = `${sectionHeading('Уроки', '', refresh)}
    <div class="tabs lesson-filters" aria-label="Статус урока">${tabs}</div>${search}
    <div id="lesson-history-results" aria-live="polite">${lessonHistoryResults()}</div>`;
}

async function loadLessonHistory({ resetFilters = false } = {}) {
  if (resetFilters) {
    lessonFilter = null;
    lessonSearch = '';
  }
  setActiveMainSection('reviews');
  activeLesson = null;
  const request = mainRequestVersion;
  reviewsEl.innerHTML = '<div class="empty">Загружаю уроки…</div>';
  if (!initData && !demoMode) {
    reviewsEl.innerHTML = '<div class="error">Откройте кабинет через кнопку в Telegram-боте.</div>';
    return;
  }
  try {
    const data = await api('/api/teacher/lesson-reviews/history');
    if (request !== mainRequestVersion) return;
    lessonHistory = data.lessons;
    renderLessonHistory();
  } catch (error) {
    if (request !== mainRequestVersion) return;
    reviewsEl.innerHTML = '<div class="error">Не удалось загрузить уроки.</div><div class="actions">'
      + '<button type="button" class="secondary" data-action="refresh-lessons">Попробовать ещё раз</button></div>';
    setStatus(error.message);
  }
}

function canEditLesson(lesson) {
  return lesson.status === 'review' || lesson.status === 'legacy';
}

function draftFor(lesson) {
  const previous = lessonDrafts.get(lesson.lesson_id);
  if (canEditLesson(lesson) && previous && previous.saved !== previous.version) return previous;
  if (!canEditLesson(lesson)) lessonDrafts.delete(lesson.lesson_id);
  const fields = Object.fromEntries(reviewFields.map(([name]) => [name, lesson[name]]));
  fields.homework_items = fields.homework_items.join('\n');
  fields.edvibe_url = lesson.edvibe_url ?? '';
  const cards = new Map(lesson.cards.map(card => [card.id, { ...card }]));
  const record = { lesson, fields, cards, version: 0, saved: 0, pending: null, timer: null };
  if (canEditLesson(lesson)) lessonDrafts.set(lesson.lesson_id, record);
  return record;
}

function recipientTemplate(lesson) {
  if (!lesson.recipients.length) return '';
  return `<section class="panel"><h2>Ученики</h2><ul class="recipient-list">${lesson.recipients.map(recipient => `
    <li>${escapeHtml(recipient.name)} <span class="badge ${recipient.telegram_connected ? 'badge-new' : 'badge-muted'}">
      ${recipient.telegram_connected ? 'Подключён к Telegram' : 'Ещё не подключён'}</span></li>`).join('')}</ul></section>`;
}

const deliveryLabels = {
  unknown: 'Нет данных об отправке',
  unlinked: 'Не подключён к Telegram',
  not_sent: 'Уведомление не отправлено',
  pending: 'Ожидает отправки',
  sent: 'Отправлено в Telegram',
  failed: 'Ошибка уведомления',
  muted: 'Уведомления отключены',
};

function lessonDeliveryTemplate(lesson) {
  const members = lesson.recipients.map(recipient => {
    const status = recipient.delivery_status || 'unknown';
    const retry = ['not_sent', 'pending', 'failed'].includes(status)
      ? `<button type="button" class="secondary" data-action="retry-notification"
        data-student-id="${recipient.student_id}"
        aria-label="${escapeHtml(recipient.name)}. Повторить уведомление">Повторить</button>` : '';
    return `<li><span>${escapeHtml(recipient.name)}</span><div class="delivery-actions">
      <span class="badge ${status === 'sent' ? 'badge-new' : 'badge-muted'}">${deliveryLabels[status]}</span>
      ${retry}</div></li>`;
  }).join('');
  return `<section class="panel delivery-summary"><h2>Отправка ученикам</h2>
    ${members ? `<ul class="recipient-list">${members}</ul>` : '<p>Нет данных об отправке этого урока.</p>'}
  </section>`;
}

function publishedEdvibeTemplate(record) {
  if (!record.lesson.recipients.length) return '';
  if (record.edvibeEdit == null) {
    return `<div class="actions"><button type="button" class="secondary" data-action="edit-published-edvibe">
      ${record.fields.edvibe_url ? 'Исправить ссылку Edvibe' : 'Добавить ссылку Edvibe'}</button></div>`;
  }
  return `<section class="panel published-edvibe">
    <label for="published-edvibe-url">Ссылка на задание в Edvibe</label>
    <input id="published-edvibe-url" name="published_edvibe_url" type="url" inputmode="url" maxlength="2048"
      value="${escapeHtml(record.edvibeEdit)}" placeholder="https://…">
    <p class="lead">Оставьте поле пустым, чтобы убрать кнопку.</p>
    <div class="actions">
      <button type="button" class="primary" data-action="save-published-edvibe">Сохранить ссылку</button>
      <button type="button" class="secondary" data-action="cancel-published-edvibe">Отмена</button>
    </div>
  </section>`;
}

function lessonMaterials(record) {
  const textBlocks = reviewFields.map(([name, label]) => {
    const value = record.fields[name];
    if (!value.trim()) return '';
    const body = name === 'homework_items'
      ? `<ul>${value.split('\n').filter(item => item.trim()).map(item => `<li>${escapeHtml(item)}</li>`).join('')}</ul>`
      : `<p class="multiline">${escapeHtml(value)}</p>`;
    const heading = name === 'focus_text' ? 'Что повторить' : label;
    return `<section><h3>${heading}</h3>${body}</section>`;
  }).join('');
  const vocabulary = [...record.cards.values()].map(card => `<li><strong>${escapeHtml(card.term)}</strong> —
    ${escapeHtml(card.translation_ru)}${card.example_sentence ? `<p>${escapeHtml(card.example_sentence)}</p>` : ''}</li>`);
  const edvibeLink = edvibeHomeworkLink(record.fields.edvibe_url);
  return `<section class="panel">${textBlocks || (edvibeLink ? '' : '<p>Задания и итоги не добавлены.</p>')}
    ${edvibeLink}
    ${vocabulary.length ? `<h3>Слова урока</h3><ul>${vocabulary.join('')}</ul>` : ''}</section>`;
}

function renderLesson(record, { preview = false, notice = '' } = {}) {
  const lesson = record.lesson;
  const phase = lessonPhases[lesson.status];
  const backLabel = preview ? 'К редактированию' : 'К списку уроков';
  const backAction = preview ? 'close-preview' : 'back-to-lessons';
  const back = `<button type="button" class="back-button" data-action="${backAction}">${icon('back')} ${backLabel}</button>`;
  const header = sectionHeading(escapeHtml(lessonName(lesson)), escapeHtml(lessonDate(lesson.lesson_at)),
    `<span class="badge badge-muted">${phase.label}</span>`);
  const status = `<p class="review-status" id="review-save-status" role="status">${escapeHtml(notice)}</p>`;
  const help = phase.help && !preview ? `<div class="empty lesson-help">${phase.help}</div>` : '';
  if (preview || !canEditLesson(lesson)) {
    const sent = lesson.status === 'sent';
    const showMaterials = preview || sent;
    const send = preview ? `<div class="lesson-review-toolbar"><div class="actions">
      <button type="button" class="primary" data-action="confirm-review" ${lesson.recipients.length ? '' : 'disabled'}>
        ${demoMode ? 'Попробовать отправку' : `Отправить ${lesson.recipients.length === 1 ? 'ученику' : 'группе'}`}
      </button></div>${status}</div>` : '';
    const refresh = showMaterials ? '' : `<div class="actions"><button type="button" class="secondary"
      data-action="refresh-lesson">Обновить статус</button></div>`;
    reviewsEl.innerHTML = `${back}${header}${help}${preview ? '<h2>Так ученик увидит урок</h2>' : ''}
      ${showMaterials ? lessonMaterials(record) : ''}${sent ? publishedEdvibeTemplate(record) : ''}
      ${sent ? lessonDeliveryTemplate(lesson) : recipientTemplate(lesson)}${refresh}${send || status}`;
    return;
  }
  const fields = reviewFields.map(([name, label]) => `<label for="review-${name}">${label}</label>
    <textarea id="review-${name}" name="${name}" maxlength="12000" data-review-field
      ${name === 'focus_text' ? 'rows="9"' : ''}>${escapeHtml(record.fields[name])}</textarea>`).join('');
  const cards = [...record.cards.values()].map(reviewCardTemplate).join('');
  reviewsEl.innerHTML = `${back}${header}${help}${recipientTemplate(lesson)}
    <article data-lesson-id="${lesson.lesson_id}"><div class="panel">${fields}
      <label for="review-edvibe-url">Ссылка на задание в Edvibe (необязательно)</label>
      <input id="review-edvibe-url" name="edvibe_url" type="url" inputmode="url" maxlength="2048"
        placeholder="https://…" value="${escapeHtml(record.fields.edvibe_url)}" data-review-field>
    </div>
    <div class="heading-line review-card-heading"><h2>Слова урока</h2>
      ${cards ? `<span class="count-pill">${record.cards.size}</span>` : ''}</div>
    ${cards ? `<div class="review-card-list">${cards}</div>` : '<p class="lead">Новых карточек по этому уроку нет.</p>'}
    <div class="lesson-review-toolbar lesson-edit-toolbar"><div class="actions">
      <button type="button" class="secondary" data-action="save-review">Сохранить</button>
      <button type="button" class="primary" data-action="preview-review">Предпросмотр</button>
    </div>${status}</div></article>`;
}

async function openLesson(lessonId, origin = null) {
  setActiveMainSection('reviews');
  activeLesson = null;
  lessonOrigin = origin;
  const request = mainRequestVersion;
  reviewsEl.innerHTML = '<div class="empty">Загружаю урок…</div>';
  if (!initData && !demoMode) {
    reviewsEl.innerHTML = '<div class="error">Откройте урок через кнопку в Telegram-боте.</div>';
    return;
  }
  try {
    const lesson = await api(`/api/teacher/lesson-reviews/${lessonId}`);
    if (request !== mainRequestVersion) return;
    activeLesson = draftFor(lesson);
    renderLesson(activeLesson);
    window.scrollTo(0, 0);
  } catch (_) {
    if (request !== mainRequestVersion) return;
    reviewsEl.innerHTML = '<div class="error">Урок недоступен.</div><div class="actions">'
      + '<button type="button" class="secondary" data-action="back-to-lessons">К списку уроков</button></div>';
  }
}

function reviewNotice(record, text) {
  if (activeMainSection === 'reviews' && activeLesson === record) {
    const status = document.getElementById('review-save-status');
    if (status) status.textContent = text;
  }
}

function updateClosingConfirmation() {
  const dirtyLesson = [...lessonDrafts.values()].some(record => record.version !== record.saved);
  if (dirtyLesson || vocabularyEdits.size) tg?.enableClosingConfirmation?.();
  else tg?.disableClosingConfirmation?.();
}

function validatedEdvibeUrl(value) {
  const url = value.trim();
  if (url && (!/^https:\/\//i.test(url) || !safeHttpsUrl(url))) {
    throw new Error('Вставьте полную ссылку на задание, начиная с https://.');
  }
  return url || null;
}

async function saveLessonDraft(record) {
  clearTimeout(record.timer);
  while (record.pending) await record.pending;
  if (record.saved === record.version) return;
  const version = record.version;
  const cards = [...record.cards.values()].map(({ id, term, translation_ru, example_sentence }) => ({
    id, term: term.trim(), translation_ru: translation_ru.trim(), example_sentence,
  }));
  if (cards.some(card => !card.term || !card.translation_ru)) throw new Error('В карточке нужны слово и перевод.');
  const payload = { ...record.fields, cards, edvibe_url: validatedEdvibeUrl(record.fields.edvibe_url),
    homework_items: record.fields.homework_items.split('\n').map(item => item.trim()).filter(Boolean) };
  reviewNotice(record, 'Сохраняю…');
  record.pending = api(`/api/teacher/lesson-reviews/${record.lesson.lesson_id}/draft`, {
    method: 'PATCH', body: JSON.stringify(payload),
  });
  try {
    await record.pending;
    record.saved = version;
    if (record.version === version) reviewNotice(record, 'Черновик сохранён');
  } finally {
    record.pending = null;
    updateClosingConfirmation();
  }
}

reviewsEl.addEventListener('input', event => {
  const field = event.target;
  if (field.name === 'lesson_search') {
    lessonSearch = field.value;
    reviewsEl.querySelector('#lesson-history-results').innerHTML = lessonHistoryResults();
    return;
  }
  const record = activeLesson;
  if (!record) return;
  if (field.name === 'published_edvibe_url') {
    record.edvibeEdit = field.value;
    return;
  }
  if (!canEditLesson(record.lesson)) return;
  const card = field.closest('[data-review-card-id]');
  if (field.matches('[data-review-field]')) record.fields[field.name] = field.value;
  else if (card && record.cards.has(Number(card.dataset.reviewCardId))) {
    record.cards.get(Number(card.dataset.reviewCardId))[field.name] = field.value;
    if (field.name === 'term') card.querySelector('[data-review-card-term]').textContent = field.value;
    if (field.name === 'translation_ru') card.querySelector('[data-review-card-translation]').textContent = field.value;
  } else return;
  record.version += 1;
  updateClosingConfirmation();
  reviewNotice(record, 'Есть несохранённые правки');
  clearTimeout(record.timer);
  record.timer = setTimeout(() => saveLessonDraft(record).catch(error => reviewNotice(record, error.message)), 700);
});

async function removeLessonCard(record, cardId) {
  if (!confirm('Удалить эту карточку из урока?')) return;
  await saveLessonDraft(record);
  await api(`/api/teacher/lesson-reviews/cards/${cardId}`, { method: 'DELETE' });
  record.cards.delete(cardId);
  if (activeMainSection === 'reviews' && activeLesson === record) renderLesson(record, { notice: 'Карточка удалена' });
}

async function publishLesson(record) {
  const { lesson_id: lessonId, status } = record.lesson;
  if (status === 'legacy' && !confirm('Отправить старый урок? Задание может уже быть у учеников.')) return;
  await saveLessonDraft(record);
  const params = status === 'legacy' ? '?acknowledge_legacy=true' : '';
  const result = await api(`/api/teacher/lesson-reviews/${lessonId}/confirm${params}`, { method: 'POST' });
  lessonDrafts.delete(lessonId);
  updateClosingConfirmation();
  record.lesson.status = 'sent';
  record.lesson.recipients = result.recipients;
  const notes = [demoMode ? 'Демо-урок опубликован.' : 'Урок опубликован.'];
  if (result.unlinked_count) notes.push(`Пока без Telegram: ${result.unlinked_count}. Задание появится после подключения.`);
  if (result.notification_failures) notes.push(`Не удалось отправить уведомления: ${result.notification_failures}.`);
  if (activeMainSection === 'reviews' && activeLesson === record) renderLesson(record, { notice: notes.join(' ') });
}

async function savePublishedEdvibe(record) {
  const edvibeUrl = validatedEdvibeUrl(record.edvibeEdit);
  reviewNotice(record, 'Сохраняю ссылку…');
  const lesson = await api(`/api/teacher/lesson-reviews/${record.lesson.lesson_id}/edvibe`, {
    method: 'PATCH', body: JSON.stringify({ edvibe_url: edvibeUrl }),
  });
  record.lesson = lesson;
  record.fields.edvibe_url = lesson.edvibe_url ?? '';
  record.edvibeEdit = null;
  const notice = lesson.recipients.some(recipient => recipient.delivery_status === 'failed')
    ? 'Ссылка обновлена в кабинете. Ошибки уведомлений указаны у учеников.'
    : 'Ссылка обновлена.';
  if (activeMainSection === 'reviews' && activeLesson === record) renderLesson(record, { notice });
}

async function retryLessonNotification(record, studentId) {
  const recipient = await api(`/api/teacher/lesson-reviews/${record.lesson.lesson_id}/notifications/${studentId}/retry`, {
    method: 'POST',
  });
  record.lesson.recipients = record.lesson.recipients.map(item => item.student_id === studentId ? recipient : item);
  if (activeMainSection === 'reviews' && activeLesson === record) renderLesson(record);
}

reviewsEl.addEventListener('click', async event => {
  const button = event.target.closest('button');
  if (!button) return;
  if (button.dataset.openLesson) return openLesson(Number(button.dataset.openLesson));
  if (button.dataset.lessonFilter) {
    lessonFilter = button.dataset.lessonFilter;
    for (const tab of reviewsEl.querySelectorAll('[data-lesson-filter]')) {
      const selected = tab.dataset.lessonFilter === lessonFilter;
      tab.classList.toggle('tab-active', selected);
      tab.setAttribute('aria-pressed', String(selected));
    }
    reviewsEl.querySelector('#lesson-history-results').innerHTML = lessonHistoryResults();
    return;
  }
  const action = button.dataset.action;
  if (action === 'refresh-lessons') return loadLessonHistory();
  if (action === 'back-to-lessons') {
    if (lessonOrigin) {
      setActiveMainSection('profiles');
      return openProfile(lessonOrigin, 'lessons');
    }
    return loadLessonHistory();
  }
  const record = activeLesson;
  if (!record || !action || record.sending) return;
  const sendsNotification = ['confirm-review', 'save-published-edvibe', 'retry-notification'].includes(action);
  record.sending = sendsNotification;
  const edvibeInput = action === 'save-published-edvibe' ? reviewsEl.querySelector('#published-edvibe-url') : null;
  if (edvibeInput) edvibeInput.disabled = true;
  button.disabled = true;
  try {
    if (action === 'edit-published-edvibe') {
      record.edvibeEdit = record.fields.edvibe_url;
      renderLesson(record);
      reviewsEl.querySelector('#published-edvibe-url')?.focus();
    }
    if (action === 'cancel-published-edvibe') {
      record.edvibeEdit = null;
      renderLesson(record);
    }
    if (action === 'save-published-edvibe') await savePublishedEdvibe(record);
    if (action === 'retry-notification') await retryLessonNotification(record, Number(button.dataset.studentId));
    if (action === 'refresh-lesson') await openLesson(record.lesson.lesson_id, lessonOrigin);
    if (action === 'save-review') {
      await saveLessonDraft(record);
      reviewNotice(record, 'Черновик сохранён');
    }
    if (action === 'preview-review') {
      while (record.saved !== record.version) await saveLessonDraft(record);
      if (activeMainSection === 'reviews' && activeLesson === record) renderLesson(record, { preview: true });
    }
    if (action === 'close-preview') renderLesson(record);
    if (action === 'delete-review-card') {
      await removeLessonCard(record, Number(button.closest('[data-review-card-id]').dataset.reviewCardId));
    }
    if (action === 'confirm-review') await publishLesson(record);
  } catch (error) {
    reviewNotice(record, error.message);
  } finally {
    record.sending = false;
    if (edvibeInput) edvibeInput.disabled = false;
    button.disabled = false;
  }
});
