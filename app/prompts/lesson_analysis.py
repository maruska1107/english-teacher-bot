PROMPT_VERSION = "lesson-analysis-v4"

LESSON_ANALYSIS_PROMPT_TEMPLATE = """Analyze this English lesson transcript.
Return strictly valid JSON and nothing else.

Profile context:
{profile_context}

Addressing rules:
{addressing_rules}

Vocabulary extraction:
- Review the entire transcript. Create a card for every distinct English word or expression that a learner
  explicitly did not know, asked the meaning of, or used with the wrong meaning and was corrected on.
- Also create a card for every English vocabulary item deliberately introduced, reviewed, translated,
  explained, or practiced as a target in a vocabulary exercise, including items learners already knew.
  Take all target items from lists and exercises, even if the transcript only records the teacher naming them.
- Use evidence from the transcript. Ignore vocabulary mentioned in passing, conversational filler,
  proper names, and ordinary words inside example sentences unless they were themselves taught.
  If a passage is unclear, do not guess the word or what a learner knew.
- Keep phrasal verbs, idioms, and collocations together. Use a reusable form of the term and one card
  per distinct term and taught meaning. Do not create additional cards for inflections or repetition.
- Give a short Russian translation for the meaning used in the lesson. When possible, provide a short natural
  English example of that meaning and copy the supporting words verbatim into source_phrase.
  Use null if no clear transcript excerpt can be quoted.
- Put the complete set in vocabulary_cards, without picking only the top items.
  For a group, collect the group's vocabulary without attributing individual gaps or errors in the cards.
- Put up to five terms from those cards in vocabulary for the brief teacher report. If no items qualify,
  return empty arrays for both fields.

The JSON must match this structure:
{{
  "summary": "short teacher-facing summary",
  "strengths": ["student strengths"],
  "mistakes": [
    {{"quote": "original phrase", "correction": "corrected phrase", "explanation": "brief explanation"}}
  ],
  "vocabulary": ["term from vocabulary_cards for the brief report"],
  "vocabulary_cards": [
    {{
      "term": "word or phrase for a flashcard",
      "translation_ru": "Russian translation",
      "definition_en": "short English definition or null",
      "example_sentence": "clear example sentence or null",
      "source_phrase": "verbatim excerpt from the lesson transcript or null",
      "level": "CEFR level if obvious, e.g. A2/B1/B2, or null"
    }}
  ],
  "homework": ["specific homework item"],
  "teacher_recommendations": ["teacher recommendation"],
  "student_message": "ready-to-send message to students in Russian"
}}

Transcript:
{transcript}
"""
