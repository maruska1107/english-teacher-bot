'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

const pythonSource = fs.readFileSync('app/api/teacher_webapp.py', 'utf8');
const lessonSource = fs.readFileSync('app/static/teacher_lessons.js', 'utf8');
const scriptStart = pythonSource.indexOf('SCRIPT = """') + 'SCRIPT = """'.length;
const scriptEnd = pythonSource.indexOf('\n"""', scriptStart);
assert.ok(scriptStart >= 'SCRIPT = """'.length && scriptEnd > scriptStart, 'teacher SCRIPT must be extractable');
const browserSource = pythonSource.slice(scriptStart, scriptEnd);

function extractFunction(name) {
  const marker = `function ${name}(`;
  const markerStart = browserSource.indexOf(marker);
  assert.notEqual(markerStart, -1, `${name} must exist`);
  const start = browserSource.slice(Math.max(0, markerStart - 6), markerStart) === 'async '
    ? markerStart - 6
    : markerStart;
  const bodyStart = browserSource.indexOf('{', markerStart);
  let depth = 0;
  let quote = '';
  let escaped = false;
  for (let index = bodyStart; index < browserSource.length; index += 1) {
    const char = browserSource[index];
    if (quote) {
      if (escaped) escaped = false;
      else if (char === '\\') escaped = true;
      else if (char === quote) quote = '';
      continue;
    }
    if (char === '"' || char === "'" || char === '`') {
      quote = char;
    } else if (char === '{') {
      depth += 1;
    } else if (char === '}') {
      depth -= 1;
      if (depth === 0) return browserSource.slice(start, index + 1);
    }
  }
  throw new Error(`unterminated function ${name}`);
}

function contextWith(functionNames, setup = '') {
  const context = vm.createContext({ AbortController, URL });
  vm.runInContext(`${setup}\n${functionNames.map(extractFunction).join('\n')}`, context);
  return context;
}

function evaluate(context, expression) {
  return vm.runInContext(expression, context);
}

test('pagination replaces batches and honors the final 303 boundary', () => {
  const context = contextWith(['imageOptionsRequestOffset', 'imageOptionsPage']);
  const result = evaluate(context, `(() => {
    const first = imageOptionsPage({ options: [] }, { options: [1, 2, 3, 99], next_offset: 3 }, 0);
    const second = imageOptionsPage(first, { options: [4, 5, 6], next_offset: 6 }, 3);
    const last = imageOptionsPage(second, { options: [7, 8, 9], next_offset: 303 }, 300);
    return { first, second, last, request300: imageOptionsRequestOffset({ nextOffset: 300 }, true),
      request303: imageOptionsRequestOffset(last, true) };
  })()`);
  assert.deepEqual(Array.from(result.first.options), [1, 2, 3]);
  assert.deepEqual(Array.from(result.second.options), [4, 5, 6]);
  assert.equal(result.request300, 300);
  assert.equal(result.last.hasMore, false);
  assert.equal(result.request303, null);
});

test('request generation invalidates and aborts stale image option responses', () => {
  const context = contextWith(
    ['beginImageOptionsRequest', 'isCurrentImageOptionsRequest', 'cancelImageOptionsRequest'],
    'const imageOptionsState = new Map(); let imageOptionsRequestGeneration = 0;',
  );
  const result = evaluate(context, `(() => {
    imageOptionsState.set(7, { open: true, options: [] });
    const oldRequest = beginImageOptionsRequest(7);
    const replacement = beginImageOptionsRequest(7);
    const oldAfterReplacement = isCurrentImageOptionsRequest(7, oldRequest.token);
    const replacementWasCurrent = isCurrentImageOptionsRequest(7, replacement.token);
    cancelImageOptionsRequest(7);
    return { oldAborted: oldRequest.controller.signal.aborted, oldAfterReplacement,
      replacementWasCurrent, replacementAborted: replacement.controller.signal.aborted,
      currentAfterCancel: isCurrentImageOptionsRequest(7, replacement.token) };
  })()`);
  assert.deepEqual(JSON.parse(JSON.stringify(result)), {
    oldAborted: true,
    oldAfterReplacement: false,
    replacementWasCurrent: true,
    replacementAborted: true,
    currentAfterCancel: false,
  });
});

test('retry loading state clears an old error and leaves controls recoverable', () => {
  const context = contextWith(['imageOptionsLoadingState']);
  const state = evaluate(context, 'imageOptionsLoadingState({ open: false, error: "failed", empty: true, loading: false })');
  assert.equal(state.open, true);
  assert.equal(state.error, '');
  assert.equal(state.empty, false);
  assert.equal(state.loading, true);
});

test('closing and reopening retries offset zero after pagination or selection errors', async () => {
  const context = contextWith(
    [
      'imageOptionsRequestOffset',
      'imageOptionsPage',
      'imageOptionsLoadingState',
      'beginImageOptionsRequest',
      'isCurrentImageOptionsRequest',
      'loadImageOptions',
      'toggleImageOptions',
    ],
    `const imageOptionsState = new Map();
    let imageOptionsRequestGeneration = 0;
    const requests = [];
    function syncDraftEditsFromDom() {}
    function renderSelectedProfile() {}
    async function api(path) {
      const state = imageOptionsState.get(7);
      requests.push({ path, error: state.error, loading: state.loading });
      return { options: [], next_offset: 3 };
    }`,
  );
  const result = await evaluate(context, `(async () => {
    const outcomes = [];
    for (const error of [
      'Не удалось загрузить картинки. Попробуйте ещё раз.',
      'Не удалось выбрать картинку. Попробуйте ещё раз.',
    ]) {
      imageOptionsState.set(7, {
        open: true,
        options: [{ image_id: 'cached' }],
        nextOffset: 6,
        error,
        loading: false,
      });
      await toggleImageOptions(7);
      await toggleImageOptions(7);
      outcomes.push({ state: imageOptionsState.get(7), request: requests.at(-1) });
    }
    return { outcomes, requestCount: requests.length };
  })()`);

  assert.equal(result.requestCount, 2);
  for (const outcome of result.outcomes) {
    assert.equal(outcome.request.path, '/api/teacher/cards/7/image-options?offset=0');
    assert.equal(outcome.request.error, '');
    assert.equal(outcome.request.loading, true);
    assert.equal(outcome.state.error, '');
  }
});

test('broken selected image hides its complete region including attribution', () => {
  const context = contextWith(['hideBrokenImageRegion']);
  const result = evaluate(context, `(() => {
    const area = { hidden: false };
    const image = { removed: [], closest: selector => selector === '.card-image-area' ? area : null,
      removeAttribute(name) { this.removed.push(name); } };
    hideBrokenImageRegion(image);
    return { hidden: area.hidden, removed: image.removed };
  })()`);
  assert.equal(result.hidden, true);
  assert.deepEqual(Array.from(result.removed), ['src']);
});

test('image templates reject unsafe URLs, escape attribution, and use no inline event handlers', () => {
  const context = contextWith(
    ['escapeHtml', 'safeHttpsUrl', 'imageAttributionTemplate', 'cardImageTemplate'],
  );
  const result = evaluate(context, `(() => ({
    unsafe: safeHttpsUrl('javascript:alert(1)'),
    html: cardImageTemplate({ image_url: 'https://images.test/x.jpg?x=<bad>',
      image_source_url: 'https://source.test/x?y=<bad>', image_creator: '<img src=x onerror=alert(1)>',
      image_license: 'by<script>', image_license_url: 'https://license.test/by' })
  }))()`);
  assert.equal(result.unsafe, '');
  assert.ok(result.html.includes('&lt;img src=x onerror=alert(1)&gt;'));
  assert.ok(result.html.includes('&lt;script&gt;'));
  assert.ok(!result.html.includes('<script>'));
  assert.ok(!/<[^>]+\son(?:error|load|click)=/i.test(result.html));
  assert.ok(result.html.includes('rel="noopener noreferrer"'));
});

test('all image management controls are disabled while an image request is busy', () => {
  assert.match(browserSource, /class="image-option"[^`]*\$\{state\.loading \? "disabled" : ""\}/s);
  assert.match(browserSource, /data-action="toggle-images"[^`]*\$\{imageBusy \? "disabled" : ""\}/s);
  assert.match(browserSource, /data-action="remove-image"[^`]*imageBusy/s);
  assert.match(browserSource, /data-action="more-images"[^`]*state\.loading/s);
});

test('teacher card UI omits hidden fields while preserving their values in update payloads', () => {
  for (const label of ['Определение на английском', 'Фраза из урока', 'Уровень']) {
    assert.equal(browserSource.includes(`<label>${label}</label>`), false, label);
  }
  assert.doesNotMatch(browserSource, /card\.definition_en\s*\?\s*`<p class="readonly-line"/);

  const context = contextWith(
    ['payloadFromCard'],
    `const draftCards = [{ id: 7, definition_en: 'kept definition', source_phrase: 'kept phrase', level: 'B1' }];`,
  );
  const payload = evaluate(context, `payloadFromCard({
    dataset: { cardId: '7' },
    querySelector(selector) {
      const values = { term: 'journey', translation_ru: 'путешествие', example_sentence: 'A long journey.' };
      const field = selector.match(/name="([^\\"]+)"/)[1];
      return { value: values[field] };
    }
  })`);
  assert.deepEqual(JSON.parse(JSON.stringify(payload)), {
    term: 'journey',
    translation_ru: 'путешествие',
    example_sentence: 'A long journey.',
    definition_en: 'kept definition',
    source_phrase: 'kept phrase',
    level: 'B1',
  });
});

test('teacher webapp exposes lesson review section and confirmation API', () => {
  assert.ok(pythonSource.includes('data-main-section="profiles"'));
  assert.ok(pythonSource.includes('data-main-section="reviews"'));
  assert.ok(pythonSource.includes('data-main-section="help"'));
  assert.ok(pythonSource.includes('bottom-nav'));
  assert.ok(lessonSource.includes('/api/teacher/lesson-reviews/history'));
  assert.ok(lessonSource.includes('/confirm'));
  assert.ok(lessonSource.includes('data-action="preview-review">Предпросмотр</button>'));
});

test('teacher lesson review embeds editable lesson cards before unified send', () => {
  const reviewCardTemplate = extractFunction('reviewCardTemplate');
  assert.ok(lessonSource.includes('map(reviewCardTemplate)'));
  assert.ok(lessonSource.includes('Слова урока'));
  assert.ok(reviewCardTemplate.includes('data-review-card-id'));
  assert.ok(reviewCardTemplate.includes('data-action="delete-review-card"'));
  assert.ok(lessonSource.includes('/api/teacher/lesson-reviews/cards/${cardId}'));
  assert.ok(lessonSource.includes('await saveLessonDraft(record)'));
});

test('teacher student detail keeps top nav stable and uses inner student tabs', () => {
  assert.ok(pythonSource.includes('data-student-tab="cards"'));
  assert.ok(pythonSource.includes('data-student-tab="homework"'));
  assert.ok(pythonSource.includes('/api/teacher/homework?profile_id='));
  assert.equal(browserSource.includes('Новых карточек:'), false);
  const renderSelectedProfile = extractFunction('renderSelectedProfile');
  assert.equal(renderSelectedProfile.includes('id="top-tabs"'), false);
  assert.equal(renderSelectedProfile.includes('👥 Ученики'), false);
  assert.ok(renderSelectedProfile.includes('Карточки'));
  assert.ok(renderSelectedProfile.includes('Домашка'));
});

test('teacher profiles section exposes webapp create student and group form', () => {
  assert.ok(browserSource.includes('Добавить ученика или группу'));
  assert.ok(browserSource.includes('data-action="show-profile-form"'));
  assert.ok(browserSource.includes('name="profile_type"'));
  assert.ok(browserSource.includes('value="individual"'));
  assert.ok(browserSource.includes('value="group"'));
  assert.ok(browserSource.includes('/api/teacher/card-profiles'));
  assert.ok(browserSource.includes('createLearningProfile'));
  assert.ok(browserSource.includes('Ссылки для учеников'));
});

test('teacher profile create form lets radio buttons switch and hides group members for individuals', () => {
  const profileCreateFormTemplate = extractFunction('profileCreateFormTemplate');
  assert.ok(profileCreateFormTemplate.includes('individualChecked'));
  assert.ok(profileCreateFormTemplate.includes('groupChecked'));
  assert.ok(profileCreateFormTemplate.includes('profile-member-fields'));
  assert.ok(profileCreateFormTemplate.includes('memberFieldsClass'));
  assert.ok(browserSource.includes('profilesEl.addEventListener("change"'));
  assert.ok(browserSource.includes('profileFormType = event.target.value'));

  const profilesClickHandlerStart = browserSource.indexOf('profilesEl.addEventListener("click"');
  const firstPreventDefault = browserSource.indexOf('event.preventDefault()', profilesClickHandlerStart);
  const firstActionButton = browserSource.indexOf('const actionButton', profilesClickHandlerStart);
  assert.ok(firstPreventDefault > firstActionButton, 'profiles click handler must not prevent radio defaults globally');
});

test('the profile name label and example follow the chosen profile type', () => {
  const context = contextWith(['escapeHtml', 'profileCreateFormTemplate'], `
    let profileFormType = "individual";
    const profileFormOpen = true;
    const profileDraft = { individual: "Анна", group: "Speaking B1", members: "" };
  `);
  const individual = evaluate(context, 'profileCreateFormTemplate()');
  assert.match(individual, /Имя ученика/);
  assert.match(individual, /placeholder="Например, Анна"/);
  assert.match(individual, /value="Анна"/);
  assert.doesNotMatch(individual, /Что добавляем|Название группы/);

  evaluate(context, 'profileFormType = "group"');
  const group = evaluate(context, 'profileCreateFormTemplate()');
  assert.match(group, /Название группы/);
  assert.match(group, /placeholder="Например, Speaking B1"/);
  assert.match(group, /value="Speaking B1"/);
  assert.match(group, /Ученики в группе \(необязательно\)/);
  assert.match(group, /Ученики появятся после входа по общей ссылке/);
  assert.doesNotMatch(group, /Имя ученика/);
});

test('creating a group opens its profile while creating an individual shows their invitation', async () => {
  for (const profileType of ['group', 'individual']) {
    const context = contextWith(['parseMemberNames', 'createLearningProfile'], `
      const calls = [];
      const controls = [{ disabled: false }, { disabled: false }];
      const fields = { profile_type: "${profileType}", profile_name: "New profile", member_names: "Anna, Maria" };
      const form = {
        isConnected: true,
        querySelector(selector) {
          return { value: fields[selector.match(/name="([a-z_]+)"/)[1]] };
        },
        querySelectorAll() { return controls; },
      };
      const button = { closest() { return form; } };
      const profilesEl = { classList: { contains() { return false; } } };
      let mainRequestVersion = 0;
      let profiles = [];
      let profileSearch = "old";
      let profileFormOpen = true;
      let createdProfileInvites = [];
      function setStatus(message) { calls.push(message); }
      function renderProfiles() { calls.push("profiles"); }
      async function openProfile(id) { calls.push(id); }
      async function api(_, { body }) {
        const payload = JSON.parse(body);
        calls.push(payload.profile_type, controls.every(control => control.disabled));
        return {
          profile: { id: 8, name: payload.name, profile_type: payload.profile_type },
          students: [{ name: "Anna", invite_link: "https://t.me/TestBot?start=student_test" }],
        };
      }
    `);
    await evaluate(context, 'createLearningProfile(button)');
    const calls = Array.from(evaluate(context, 'calls'));
    if (profileType === 'group') assert.deepEqual(calls, ['group', true, 8]);
    else assert.deepEqual(calls, ['individual', true, 'profiles', 'Ученик создан']);
    assert.equal(evaluate(context, 'createdProfileInvites.length'), profileType === 'group' ? 0 : 1);
    assert.equal(evaluate(context, 'profiles.length'), 1);
    assert.equal(evaluate(context, 'profileFormOpen'), false);
  }
});

test('group profiles open on overview while individual profiles and lesson links keep their tabs', async () => {
  const context = contextWith(['openProfile'], `
    const profiles = [{id: 1, profile_type: "group"}, {id: 2, profile_type: "individual"}];
    const profilesEl = {classList: {add() {}}};
    const detailEl = {classList: {remove() {}}};
    let selectedProfile, currentTab, addFormOpen, selectedStudentTab, selectedHomeworkItems;
    let profileRequestVersion = 0;
    const visited = [];
    function cancelAllImageOptionsRequests() {}
    async function loadProfileTab() { visited.push(selectedStudentTab); }
  `);
  await evaluate(context, 'openProfile(1)');
  await evaluate(context, 'openProfile(2)');
  await evaluate(context, 'openProfile(1, "lessons")');
  assert.deepEqual(Array.from(evaluate(context, 'visited')), ['overview', 'cards', 'lessons']);
});

test('teacher student detail unifies student tabs and active content in one panel', () => {
  const renderSelectedProfile = extractFunction('renderSelectedProfile');
  assert.ok(renderSelectedProfile.includes('student-workspace'));
  assert.ok(renderSelectedProfile.includes('${content}'));
  assert.equal(renderSelectedProfile.includes('<section class="panel">\n      <h2>${escapeHtml(selectedProfile.name)}</h2>'), false);
  assert.equal(renderSelectedProfile.includes('${content}`;'), false);
  const profileTemplate = extractFunction('profileTemplate');
  assert.ok(profileTemplate.includes('profileTypeLabel(profile)'));
  assert.equal(profileTemplate.includes('new_card_count'), false);
  assert.equal(profileTemplate.includes('published_card_count'), false);
});
