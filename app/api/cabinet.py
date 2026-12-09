from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.repositories.students import StudentRepository
from app.repositories.users import UserRepository
from app.telegram.webapp_auth import TelegramWebAppAuthError, verify_telegram_webapp_init_data
from app.telegram.webapp_links import STUDENT_WEBAPP_PATH, TEACHER_WEBAPP_PATH

router = APIRouter()
STATIC_DIR = Path(__file__).resolve().parents[1] / "static"
THEME_STYLE = (STATIC_DIR / "webapp_theme.css").read_text(encoding="utf-8")
CABINET_SWITCH_SCRIPT = (STATIC_DIR / "cabinet_switch.js").read_text(encoding="utf-8")
PAGE = """<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#f5efe5">
  <title>Кабинет TutorHelper</title>
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <style>""" + THEME_STYLE + """
    body { margin: 24px; background: var(--page-bg); color: var(--text); font: 16px/1.5 var(--sans); }
  </style>
</head>
<body>
  <p id="status" role="status">Открываю кабинет…</p>
  <script>
    async function openCabinet() {
      const app = window.Telegram?.WebApp;
      const status = document.getElementById("status");
      app?.ready();
      if (!app?.initData) {
        status.textContent = "Откройте кабинет через меню бота в Telegram.";
        return;
      }

      try {
        const response = await fetch("/api/cabinet/destination", {
          cache: "no-store",
          headers: { "x-telegram-init-data": app.initData },
        });
        if (response.status === 403) {
          status.textContent = "Кабинет пока недоступен. Отправьте /start или откройте приглашение от преподавателя.";
          return;
        }
        if (!response.ok) throw new Error("Cannot open cabinet");
        const { path } = await response.json();
        if (path !== "/teacher/cards" && path !== "/student/cards") throw new Error("Invalid destination");
        const params = new URLSearchParams(window.location.hash.slice(1));
        params.set("tgWebAppData", app.initData);
        window.location.replace(path + "#" + params.toString());
      } catch {
        status.textContent = "Не удалось открыть кабинет. Закройте окно и попробуйте ещё раз.";
      }
    }

    openCabinet();
  </script>
</body>
</html>"""


@router.get("/cabinet", response_class=HTMLResponse)
def cabinet_entry() -> str:
    return PAGE


@router.get("/api/cabinet/destination")
def cabinet_destination(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    x_telegram_init_data: Annotated[str | None, Header()] = None,
    switch_from: Literal["teacher", "student"] | None = None,
) -> dict[str, str]:
    if not x_telegram_init_data:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Telegram WebApp initData is required")
    try:
        user_id = verify_telegram_webapp_init_data(x_telegram_init_data, settings).user.id
    except TelegramWebAppAuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

    is_linked_student = StudentRepository(session).get_by_telegram_user_id(user_id) is not None
    can_switch = settings.can_switch_cabinets(user_id)
    if switch_from is not None:
        if not can_switch or not is_linked_student:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cabinet switching is not available")
        return {"path": STUDENT_WEBAPP_PATH if switch_from == "teacher" else TEACHER_WEBAPP_PATH}
    if is_linked_student and not can_switch:
        return {"path": STUDENT_WEBAPP_PATH}
    if user_id in settings.allowed_teacher_ids or (
        settings.zoom_review_access_enabled and UserRepository(session).get_by_telegram_id(user_id) is not None
    ):
        return {"path": TEACHER_WEBAPP_PATH}
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cabinet is not available")
