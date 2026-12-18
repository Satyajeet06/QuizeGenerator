import os
from pathlib import Path
import sys
import time
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

if getattr(sys, "frozen", False):
  load_dotenv(Path(sys.executable).parent / ".env")
load_dotenv()

DIFFICULTY_GUIDELINES = {
    "Easy": (
        "Focus on direct recall, core definitions, and foundational facts"
        " explicitly stated in the material, with clearly distinguishable"
        " distractors."
    ),
    "Medium": (
        "Focus on conceptual understanding, cause-and-effect relationships,"
        " comparisons, and moderate application with plausible distractors."
    ),
    "Hard": (
        "Focus on deep analytical reasoning, multi-step problem solving, edge"
        " cases, subtle distinctions, and closely related challenging"
        " distractors."
    ),
}


# --- Pydantic Schemas ---
class MCQItem(BaseModel):
  question: str = Field(description="The multiple-choice question.")
  options: list[str] = Field(description="Exactly 4 answer choices.")
  correct_answer: str = Field(
      description="The exact text of the correct option from the options list."
  )
  explanation: str = Field(
      description="Brief explanation of why this answer is correct."
  )


class FlashcardItem(BaseModel):
  term: str = Field(description="Key concept, formula, or term.")
  definition: str = Field(
      description="Clear, concise definition or explanation."
  )
  quick_quiz: MCQItem = Field(
      description=(
          "A single multiple-choice check question (with 4 options,"
          " correct_answer, and explanation) testing this flashcard concept."
      )
  )


class StudyMaterial(BaseModel):
  title: str = Field(description="A concise title for the study notes.")
  flashcards: list[FlashcardItem] = Field(
      description=(
          "10 to 12 key term-definition flashcards, each paired with a"
          " quick_quiz MCQ."
      )
  )
  quiz: list[MCQItem] = Field(
      description="Multiple-choice questions based strictly on the notes."
  )


# --- Resilient AI Generation Function ---
def generate_study_kit(
    notes_text: str = "",
    num_questions: int = 15,
    difficulty: str = "Medium",
    image_bytes: bytes | None = None,
    image_mime_type: str | None = None,
) -> StudyMaterial:
  api_key = os.getenv("GEMINI_API_KEY")
  if not api_key:
    raise ValueError(
        "GEMINI_API_KEY not found. Please set it in your .env file."
    )

  if not notes_text.strip() and not image_bytes:
    raise ValueError("Please provide study notes text, a PDF, or an image.")

  difficulty_rule = DIFFICULTY_GUIDELINES.get(
      difficulty, DIFFICULTY_GUIDELINES["Medium"]
  )
  client = genai.Client(api_key=api_key)

  source_section = (
      "Analyze the attached study notes image (including handwritten/printed"
      " text, diagrams, formulas, and tables)."
      if image_bytes
      else f"STUDY NOTES:\n    {notes_text[:25000]}"
  )
  if image_bytes and notes_text.strip():
    source_section += f"\n\nADDITIONAL NOTES:\n    {notes_text[:10000]}"

  prompt = f"""
    You are an expert academic tutor. Analyze the following student study material and generate a complete quiz & flashcard study kit.
    - Difficulty level: {difficulty} — {difficulty_rule}
    - Flashcards: Generate 10 to 12 flashcards covering the most important terms, concepts, or formulas. Each flashcard MUST include its own `quick_quiz` MCQ (4 options, verbatim `correct_answer`, and clear `explanation`) tailored to the {difficulty} difficulty level.
    - Practice Quiz: Generate EXACTLY {num_questions} MCQ questions in `quiz` (do not generate fewer or more than {num_questions}), each with 4 distinct options, verbatim `correct_answer`, and `explanation`, tailored to the {difficulty} difficulty level.
    - Base all flashcards, questions, options, and explanations strictly on the provided material.

    {source_section}
    """

  contents = (
      [
          prompt,
          types.Part.from_bytes(
              data=image_bytes,
              mime_type=image_mime_type or "image/png",
          ),
      ]
      if image_bytes
      else prompt
  )

  # Try primary model, then retry/fallback if 503 high demand occurs
  models_to_try = [
      "gemini-3.8-flash",
      "gemini-3.8-flash",
      "gemini-3.8-flash-lite",
  ]
  last_error = None

  for attempt, model_name in enumerate(models_to_try):
    try:
      response = client.models.generate_content(
          model=model_name,
          contents=contents,
          config=types.GenerateContentConfig(
              response_mime_type="application/json",
              response_schema=StudyMaterial,
              temperature=0.3,
          ),
      )
      parsed = response.parsed
      if parsed is None:
        raise RuntimeError(
            "AI returned an empty structured response. Please try again."
        )
      if len(parsed.quiz) > num_questions:
        parsed.quiz = parsed.quiz[:num_questions]
      return parsed
    except Exception as e:
      last_error = e
      if "503" in str(e) or "UNAVAILABLE" in str(e):
        time.sleep(2 * (attempt + 1))  # Wait 2s, then 4s before retrying
        continue
      raise e  # Raise immediately for non-temporary errors (like invalid API key)

  raise RuntimeError(
      f"All model attempts busy due to server demand. Please try again: {last_error}"
  )
