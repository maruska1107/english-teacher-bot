let profileLessons = [];
let profileSettings = null;
const profileInvites = new Map();
const profileApi = '/api/teacher/card-profiles';
const zoomConnectionHint = `<p class="readonly-line">
  Если Zoom покажет ошибку, попробуйте пройти авторизацию в браузере с выключенным VPN.
</p>`;

async function loadProfileTab() {
  const request = profileRequestVersion;
  const profileId = selectedProfile.id;
  setStatus('');
  renderSelectedProfile('<div class="empty">Загружаю…</div>');
  try {
    if (selectedStudentTab === 'cards') return await loadProfileCards();
    if (selectedStudentTab === 'homework') return await loadSelectedHomework();
    if (selectedStudentTab === 'lessons') {
      const { lessons } = await api(`/api/teacher/lesson-reviews/history?profile_id=${profileId}`);
      if (request !== profileRequestVersion) return;
      profileLessons = lessons;
    } else {
      const data = await api(`${profileApi}/${profileId}/settings`);
      if (request !== profileRequestVersion) return;
      profileSettings = data;
    }
    renderSelectedProfile();
  } catch (error) {
    if (request !== profileRequestVersion) return;
    renderSelectedProfile(`<div class="error">${escapeHtml(error.message)}</div><div class="actions">
      <button type="button" class="secondary" data-action="refresh-profile">Попробовать ещё раз</button></div>`);
  }
}

function renderGroupOverview() {
  const { group_invite_link: link, zoom_connected: zoomConnected, zoom_meeting_ids: meetings, students } = profileSettings;
  const connected = students.filter(student => student.telegram_connected).length;
  const ordered = [...students].sort((a, b) => Number(b.telegram_connected) - Number(a.telegram_connected));
  const participants = ordered.map(student => `<li>
    <span class="group-participant-name">${escapeHtml(student.name)}</span>
    <span class="badge ${student.telegram_connected ? 'badge-new' : 'badge-muted'}">
      ${student.telegram_connected ? 'Подключён' : 'Ждёт подключения'}</span>
  </li>`).join('');
  const invite = link ? groupInviteCopyTemplate(link, 'copy-group-invite')
    : `<button type="button" class="primary" data-action="renew-group-invite">Создать общую ссылку</button>`;

  return `<div class="student-tab-content group-overview">
    <section class="group-overview-section">
      <h3>Приглашение</h3>${invite}
      <p class="review-status" id="group-invite-status" role="status"></p>
    </section>
    <section class="group-overview-section">
      <div class="group-overview-heading">
        <h3>Zoom</h3><span class="badge ${meetings.length ? 'badge-new' : 'badge-muted'}">
          ${meetings.length ? 'Конференция привязана' : 'Конференция не привязана'}</span>
      </div>
      ${!zoomConnected ? `<p class="readonly-line">Аккаунт Zoom ещё не подключён.</p>
        <button type="button" class="ghost section-add" data-action="connect-zoom">Подключить Zoom</button>
        ${zoomConnectionHint}` : ''}
      <details class="group-zoom-details" ${profileSettings.zoom_available_meeting_ids?.length ? 'open' : ''}>
        <summary class="secondary">${meetings.length ? 'Добавить встречу' : 'Привязать встречу'}</summary>
        ${profileZoomFormTemplate('Привязать')}
      </details>
      <p class="review-status" id="profile-settings-status" role="status"></p>
    </section>
    <section class="group-overview-section">
      <div class="group-overview-heading">
        <div><h3>Ученики</h3>
          ${students.length ? `<p class="readonly-line">Подключились ${connected} из ${students.length}</p>` : ''}
        </div>
        <button type="button" class="group-icon" data-action="refresh-profile"
          aria-label="Обновить список учеников" title="Обновить список учеников">${icon("refresh")}</button>
      </div>
      ${participants ? `<ul class="recipient-list">${participants}</ul>`
        : '<p class="readonly-line">Ученики появятся после входа по приглашению.</p>'}
    </section>
  </div>`;
}

function groupInviteSettingsTemplate() {
  if (selectedProfile.profile_type !== 'group') return '';
  const link = profileSettings.group_invite_link;
  return `<section class="group-invite-settings">
    <h2>Приглашение в группу</h2>
    ${link ? groupInviteCopyTemplate(link, 'copy-group-invite') : ''}
    <div class="actions"><button type="button" class="${link ? 'ghost' : 'primary'}" data-action="renew-group-invite">
      ${link ? 'Обновить ссылку' : 'Создать общую ссылку'}</button></div>
    <p class="review-status" id="group-invite-status" role="status"></p>
  </section>`;
}

function profileZoomFormTemplate(buttonLabel) {
  const savedMeetings = profileSettings.zoom_available_meeting_ids || [];
  const linkForm = `<form data-profile-zoom><label for="profile-zoom-link">Ссылка на конференцию</label>
    <input id="profile-zoom-link" name="zoom_link" placeholder="https://zoom.us/j/…" inputmode="url" maxlength="2048" required>
    <div class="actions"><button type="submit" class="primary">${buttonLabel}</button></div></form>`;
  if (!savedMeetings.length) return linkForm;

  const options = savedMeetings.map(id => `<option value="${escapeHtml(id)}">Конференция ${escapeHtml(id)}</option>`);
  return `<form data-profile-zoom>
    <label for="profile-zoom-meeting">Сохранённая конференция</label>
    <select id="profile-zoom-meeting" name="meeting_id" required>
      <option value="" disabled selected>Выберите конференцию</option>${options.join('')}
    </select>
    <div class="actions"><button type="submit" class="primary">${buttonLabel}</button></div>
  </form>
  <details class="group-zoom-details"><summary class="secondary">Добавить по ссылке</summary>${linkForm}</details>`;
}

function renderProfileSettings() {
  const meetings = profileSettings.zoom_meeting_ids.map(id => `<li><span>Конференция ${escapeHtml(id)}</span>
    <button type="button" class="ghost" data-action="detach-zoom" data-meeting-id="${escapeHtml(id)}">Отвязать</button></li>`);
  const rows = profileSettings.students.map(student => {
    const url = profileInvites.get(student.id);
    const action = url ? `<button type="button" class="secondary" data-action="copy-profile-invite"
        data-student-id="${student.id}">Копировать ссылку</button>`
      : `<button type="button" class="secondary" data-action="renew-profile-invite"
        data-student-id="${student.id}">Создать приглашение</button>`;
    return `<li class="invite-row"><div><strong>${escapeHtml(student.name)}</strong>
      <span class="invite-caption">${student.telegram_connected ? 'Подключён к Telegram' : 'Ещё не подключён'}</span></div>
      ${student.telegram_connected ? '' : action}${url && !student.telegram_connected ? `<code>${escapeHtml(url)}</code>` : ''}</li>`;
  });
  return `<div class="student-tab-content">${groupInviteSettingsTemplate()}<h2>Zoom</h2>
    <p class="lead">${profileSettings.zoom_connected ? 'Аккаунт Zoom подключён.' : 'Подключите аккаунт Zoom для разбора записей.'}</p>
    ${profileSettings.zoom_connected ? '' : `<div class="actions">
      <button type="button" class="secondary" data-action="connect-zoom">Подключить Zoom</button>
      <button type="button" class="ghost" data-action="refresh-profile">Обновить статус</button></div>${zoomConnectionHint}`}
    ${meetings.length ? `<ul class="meeting-list">${meetings.join('')}</ul>` : '<p class="lead">Конференции пока не привязаны.</p>'}
    ${profileZoomFormTemplate('Привязать Zoom')}
    <p class="review-status" id="profile-settings-status" role="status"></p>
    <h3>Доступ учеников</h3>${rows.length ? `<ul class="invite-links">${rows.join('')}</ul>` : '<p>Здесь появятся ученики.</p>'}</div>`;
}

function profileSettingsNotice(text) {
  const status = document.getElementById('profile-settings-status');
  if (status) status.textContent = text;
}

detailEl.addEventListener('submit', async event => {
  const form = event.target;
  if (!form.matches('form[data-profile-zoom]')) return;
  event.preventDefault();
  const request = profileRequestVersion;
  const button = form.querySelector('button[type="submit"]');
  const savedMeeting = form.elements.namedItem('meeting_id');
  const payload = savedMeeting ? { meeting_id: savedMeeting.value } : { meeting_url: form.elements.zoom_link.value.trim() };
  button.disabled = true;
  try {
    const data = await api(`${profileApi}/${selectedProfile.id}/zoom`, {
      method: 'PUT', body: JSON.stringify(payload),
    });
    if (request !== profileRequestVersion) return;
    profileSettings = data;
    renderSelectedProfile();
    profileSettingsNotice('Конференция привязана.');
  } catch (error) {
    if (request === profileRequestVersion) profileSettingsNotice(error.message);
  } finally {
    button.disabled = false;
  }
});

async function handleProfileSettingsAction(button) {
  const action = button.dataset.action;
  if (action === 'refresh-profile') return loadProfileTab();
  if (action === 'copy-group-invite') return copyGroupInvite(button, profileSettings.group_invite_link);
  if (action === 'renew-group-invite') {
    if (profileSettings.group_invite_link && !confirm('Обновить ссылку? Прежняя ссылка перестанет действовать.')) return;
    const request = profileRequestVersion;
    button.disabled = true;
    try {
      const result = await api(`${profileApi}/${selectedProfile.id}/group-invite`, { method: 'POST' });
      if (request !== profileRequestVersion) return;
      profileSettings.group_invite_link = result.invite_link;
      renderSelectedProfile();
      document.getElementById('group-invite-status').textContent = 'Ссылка готова.';
    } catch (error) {
      if (request === profileRequestVersion) {
        document.getElementById('group-invite-status').textContent = error.message;
      }
    } finally {
      button.disabled = false;
    }
    return;
  }
  if (!['connect-zoom', 'detach-zoom', 'renew-profile-invite', 'copy-profile-invite'].includes(action)) return;
  const request = profileRequestVersion;
  const profileId = selectedProfile.id;
  const studentId = Number(button.dataset.studentId);
  button.disabled = true;
  try {
    if (action === 'connect-zoom') {
      const { authorization_url: url } = await api(`${profileApi}/zoom-connect`, { method: 'POST' });
      if (request !== profileRequestVersion) return;
      if (tg?.openLink) tg.openLink(url);
      else window.location.assign(url);
      return;
    }
    if (action === 'detach-zoom') {
      if (!confirm('Отвязать конференцию от этого профиля?')) return;
      const data = await api(`${profileApi}/${profileId}/zoom/${encodeURIComponent(button.dataset.meetingId)}`, {
        method: 'DELETE',
      });
      if (request !== profileRequestVersion) return;
      profileSettings = data;
      renderSelectedProfile();
      profileSettingsNotice('Конференция отвязана.');
      return;
    }
    if (action === 'renew-profile-invite') {
      const { invite_link: url } = await api(`${profileApi}/${profileId}/students/${studentId}/invite`, { method: 'POST' });
      profileInvites.set(studentId, url);
      if (request !== profileRequestVersion) return;
      renderSelectedProfile();
      profileSettingsNotice('Новое приглашение готово. Отправьте его ученику.');
      return;
    }
    await navigator.clipboard.writeText(profileInvites.get(studentId));
    if (request === profileRequestVersion) profileSettingsNotice('Ссылка скопирована.');
  } catch (error) {
    if (request === profileRequestVersion) profileSettingsNotice(action === 'copy-profile-invite'
      ? 'Выделите ссылку под именем ученика и скопируйте её.' : error.message);
  } finally {
    button.disabled = false;
  }
}

function vocabularyNotice(cardId, message) {
  const edits = vocabularyEdits.get(cardId);
  if (edits) edits.notice = message;
  const status = detailEl.querySelector(`[data-card-id="${cardId}"] [data-card-save-status]`);
  if (status) status.textContent = message;
}

function queueVocabularyEdit(cardEl) {
  const cardId = Number(cardEl.dataset.cardId);
  const edits = vocabularyEdits.get(cardId) || { version: 0, pending: null };
  edits.data = payloadFromCard(cardEl);
  edits.version += 1;
  vocabularyEdits.set(cardId, edits);
  draftCards = draftCards.map(card => card.id === cardId ? { ...card, ...edits.data } : card);
  vocabularyNotice(cardId, 'Есть несохранённые правки');
  updateClosingConfirmation();
  clearTimeout(edits.timer);
  edits.timer = setTimeout(() => saveVocabularyEdit(cardId).catch(error => vocabularyNotice(cardId, error.message)), 700);
}

async function saveVocabularyEdit(cardId) {
  const edits = vocabularyEdits.get(cardId);
  if (!edits) return;
  clearTimeout(edits.timer);
  while (edits.pending) await edits.pending;
  if (vocabularyEdits.get(cardId) !== edits) return;
  const version = edits.version;
  if (!edits.data.term.trim() || !edits.data.translation_ru.trim()) throw new Error('В карточке нужны слово и перевод.');
  vocabularyNotice(cardId, 'Сохраняю…');
  edits.pending = api(`/api/teacher/cards/${cardId}`, { method: 'PATCH', body: JSON.stringify(edits.data) });
  try {
    await edits.pending;
    if (edits.version === version) {
      vocabularyNotice(cardId, 'Сохранено');
      vocabularyEdits.delete(cardId);
    }
  } finally {
    edits.pending = null;
    updateClosingConfirmation();
  }
}

const requestedLesson = new URLSearchParams(window.location.search).get('lesson');
if (demoMode) {
  openLesson(exampleLesson.lesson_id);
} else if (requestedLesson && /^[1-9]\d*$/.test(requestedLesson) && Number.isSafeInteger(Number(requestedLesson))) {
  openLesson(Number(requestedLesson));
} else {
  renderTeacherHome();
}
