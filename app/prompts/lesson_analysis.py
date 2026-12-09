PROMPT_VERSION = "lesson-analysis-v6"

LESSON_ANALYSIS_PROMPT_TEMPLATE = """Analyze this English lesson transcript.
Return strictly valid JSON and nothing else.

Profile context:
{profile_context}

Addressing rules:
{addressing_rules}

Short lesson report:
- Use Russian for the topic, observations, explanations, and instructions. Keep English examples in English.
- In summary, describe the topic and how learners practiced in one or two short sentences.
  If the topic is unclear, use "".
- In mistakes, prioritize recurring error patterns and errors that affect meaning. Include up to four distinct
  patterns and use the most representative verbatim learner quote for each. Ignore slips caused by the
  transcription. For each, provide a short Russian pattern title, the corrected phrase, a specific explanation,
  and one short English model or drill suggestion if useful. Keep group examples anonymous.
- In strengths, give at most two short, specific observations supported by the lesson. Omit generic praise.
- In homework, include only tasks the teacher explicitly assigned to complete after class. Keep the assigned
  details, and leave the list empty if none were assigned. Do not invent a task, link, deadline, or result.
- Use empty lists for sections without evidence. Do not add a greeting, a closing, or a separate summary for students.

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
- If no items qualify, return an empty vocabulary_cards array.

The JSON must match this structure:
{{
  "summary": "one or two concise sentences in Russian, or an empty string",
  "strengths": ["short observation based on the transcript"],
  "mistakes": [
    {{
      "pattern": "short Russian heading for this error pattern",
      "quote": "original learner phrase",
      "correction": "corrected phrase",
      "explanation": "explain why this particular correction is needed",
      "practice": "one short practice example or suggestion, or null"
    }}
  ],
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
  "homework": ["exercise explicitly assigned for after class"]
}}

Transcript:
{transcript}
"""
