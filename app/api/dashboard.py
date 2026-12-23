import base64
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "static"
DASHBOARD_JS = (STATIC / "dashboard.js").read_text(encoding="utf-8")
_SPRITE = base64.b64encode((STATIC / "assets" / "lavender.webp").read_bytes()).decode("ascii")
DASHBOARD_CSS = (STATIC / "dashboard.css").read_text(encoding="utf-8").replace("SPRITE_DATA", _SPRITE)


def cabinet_header(*, teacher: bool, switch: str, demo: bool = False) -> str:
    role = "Демо-урок" if demo else "Преподаватель" if teacher else "Ученик"
    extra = "" if teacher else """
      <button class="outline-action" type="button" data-section="stats">Статистика</button>"""
    return f"""
    <header class="cabinet-header">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 22V3h14v19l-7-4z"/></svg>
      <strong>TutorHelper</strong><span>{role}</span>
    </header>
    <section id="dashboard" hidden></section>
    <section id="preferences" hidden>
      <h1>Мой профиль</h1>
      <div class="theme-field">
        <label for="appearance">Оформление</label>
        <select id="appearance">
          <option value="auto">Как в Telegram</option>
          <option value="light">Светлое</option>
          <option value="dark">Тёмное</option>
        </select>
      </div>
      {switch}{extra}
    </section>"""
