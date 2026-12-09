WEBAPP_ORIGIN = "https://englishtutorai.ru"
TEACHER_WEBAPP_PATH = "/teacher/cards"
TEACHER_DEMO_PATH = "/teacher/demo"
STUDENT_WEBAPP_PATH = "/student/cards"
CABINET_ENTRY_URL = f"{WEBAPP_ORIGIN}/cabinet"
TEACHER_WEBAPP_URL = f"{WEBAPP_ORIGIN}{TEACHER_WEBAPP_PATH}"
TEACHER_DEMO_URL = f"{WEBAPP_ORIGIN}{TEACHER_DEMO_PATH}"
STUDENT_WEBAPP_URL = f"{WEBAPP_ORIGIN}{STUDENT_WEBAPP_PATH}"


def teacher_lesson_url(lesson_id: int) -> str:
    return f"{TEACHER_WEBAPP_URL}?lesson={lesson_id}"


def student_lesson_url(lesson_id: int) -> str:
    return f"{STUDENT_WEBAPP_URL}?lesson={lesson_id}"
