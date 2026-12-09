const exampleLesson = JSON.parse(document.getElementById("demo-lesson-data").textContent);

function demoLessonApi(path, { method = "GET", body } = {}) {
  const base = "/api/teacher/lesson-reviews";
  const lesson = `${base}/${exampleLesson.lesson_id}`;
  if (method === "GET" && path === `${base}/history`) return { lessons: [exampleLesson] };
  if (method === "GET" && path === lesson) return exampleLesson;
  if (method === "PATCH" && path === `${lesson}/draft` && exampleLesson.status === "review") {
    const { cards, ...fields } = JSON.parse(body);
    const edits = new Map(cards.map(card => [card.id, card]));
    Object.assign(exampleLesson, fields, {
      cards: exampleLesson.cards.map(card => ({ ...card, ...edits.get(card.id) })),
    });
    return exampleLesson;
  }
  const cardPath = path.match(/^\/api\/teacher\/lesson-reviews\/cards\/(\d+)$/);
  if (method === "DELETE" && cardPath && exampleLesson.status === "review") {
    exampleLesson.cards = exampleLesson.cards.filter(card => card.id !== Number(cardPath[1]));
    return;
  }
  if (method === "POST" && path === `${lesson}/confirm` && exampleLesson.status === "review") {
    exampleLesson.status = "sent";
    exampleLesson.recipients = exampleLesson.recipients.map(recipient => ({ ...recipient, delivery_status: "muted" }));
    return { recipients: exampleLesson.recipients, unlinked_count: 0, notification_failures: 0 };
  }
  if (method === "PATCH" && path === `${lesson}/edvibe` && exampleLesson.status === "sent") {
    exampleLesson.edvibe_url = JSON.parse(body).edvibe_url;
    return exampleLesson;
  }
  throw new Error("Это действие недоступно в демо-уроке.");
}
