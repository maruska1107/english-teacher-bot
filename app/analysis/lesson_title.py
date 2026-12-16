import re

MAX_TITLE_LENGTH = 36
MAX_TITLE_WORDS = 5
INTRO = re.compile(
    r"^(?:(?:сегодня|на уроке|мы|ученики|ученик|ученица|практиковали|отрабатывали|"
    r"тренировали|обсудили|обсуждали|изучали|повторили|разобрали|учились)\s+)+",
    re.IGNORECASE,
)


def lesson_title(title: str, summary: str) -> str:
    """Keep the original review intact, including for lessons predating titles."""
    for source in (title, summary):
        first = re.split(r"[.!?…\n]", source.strip(), maxsplit=1)[0]
        phrase = INTRO.sub("", " ".join(first.split())).strip(' «»"')
        words = phrase.split()[:MAX_TITLE_WORDS]
        while words and (
            len(" ".join(words)) > MAX_TITLE_LENGTH
            or words[-1].lower() in {"в", "во", "о", "об", "и", "с", "на", "по", "для", "из", "к", "а", "или"}
        ):
            words.pop()
        result = " ".join(words).rstrip(" ,;:–—-")
        if result and (len(words) > 1 or len(phrase.split()) == 1):
            return result
    return ""
