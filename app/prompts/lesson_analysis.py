from pathlib import Path

PROMPT_VERSION = "lesson-analysis-v7"
LESSON_ANALYSIS_PROMPT_TEMPLATE = Path(__file__).with_suffix(".md").read_text(encoding="utf-8")
