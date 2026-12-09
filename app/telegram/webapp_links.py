TEACHER_WEBAPP_URL = "https://englishtutorai.ru/teacher/cards"
STUDENT_WEBAPP_URL = "https://englishtutorai.ru/student/cards"


def teacher_lesson_url(lesson_id: int) -> str:
    return f"{TEACHER_WEBAPP_URL}?lesson={lesson_id}"


def student_lesson_url(lesson_id: int) -> str:
    return f"{STUDENT_WEBAPP_URL}?lesson={lesson_id}"
