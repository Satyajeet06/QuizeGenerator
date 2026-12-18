from datetime import datetime
import json
from pathlib import Path
import sys
import time

from ai_engine import generate_study_kit
import pandas as pd
from pdf_utils import extract_text_from_pdf
import streamlit as st

st.set_page_config(
    page_title="Smart Study Quiz Generator",
    page_icon="🎓",
    layout="wide",
)

APP_DATA_DIR = (
    Path(sys.executable).parent
    if getattr(sys, "frozen", False)
    else Path(__file__).parent
)
RECORDS_FILE = APP_DATA_DIR / "performance_records.json"

IMAGE_MIME_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def load_performance_records() -> list[dict]:
  """Loads saved quiz attempt records from disk."""
  if not RECORDS_FILE.exists():
    return []
  try:
    data = json.loads(RECORDS_FILE.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else []
  except (json.JSONDecodeError, OSError):
    return []


def save_performance_records(records: list[dict]) -> None:
  """Persists quiz attempt records to disk."""
  RECORDS_FILE.write_text(
      json.dumps(records, indent=2),
      encoding="utf-8",
  )


def format_duration(seconds: float) -> str:
  """Formats elapsed seconds as MM:SS or HH:MM:SS."""
  total_seconds = max(0, int(round(seconds)))
  hours, remainder = divmod(total_seconds, 3600)
  minutes, secs = divmod(remainder, 60)
  if hours > 0:
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"
  return f"{minutes:02d}:{secs:02d}"


def _init_session_state() -> None:
  defaults = {
      "study_kit": None,
      "kit_id": 0,
      "kit_difficulty": "Medium",
      "quiz_submitted": False,
      "quiz_start_time": None,
      "quiz_end_time": None,
      "quiz_elapsed_seconds": None,
      "quiz_attempt_id": 0,
      "input_mode": "Upload PDF / Image",
      "num_questions": 15,
      "difficulty": "Medium",
  }
  for key, value in defaults.items():
    if key not in st.session_state:
      st.session_state[key] = value
  if "performance_records" not in st.session_state:
    st.session_state.performance_records = load_performance_records()


def _reset_quiz_attempt() -> None:
  st.session_state.quiz_submitted = False
  st.session_state.quiz_start_time = None
  st.session_state.quiz_end_time = None
  st.session_state.quiz_elapsed_seconds = None
  st.session_state.quiz_attempt_id += 1


def _start_timer_if_needed() -> None:
  if (
      not st.session_state.quiz_submitted
      and st.session_state.quiz_start_time is None
  ):
    st.session_state.quiz_start_time = time.time()


@st.fragment(run_every=1)
def _render_live_timer(total_questions: int, attempt_id: int) -> None:
  if (
      st.session_state.quiz_start_time is not None
      and not st.session_state.quiz_submitted
  ):
    elapsed = time.time() - st.session_state.quiz_start_time
    answered = sum(
        1
        for i in range(total_questions)
        if st.session_state.get(f"q_{attempt_id}_{i}") is not None
    )
    st.markdown(
        f"""
        <div class="timer-banner">
            <span>⏱️ <strong>Timer Running:</strong> {format_duration(elapsed)}</span>
            <span><strong>Answered:</strong> {answered} / {total_questions}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


_init_session_state()

# --- Theme-aware Styling (White+Mint Light / Obsidian+Mint Dark) ---
st.markdown(
    """
    <style>
    .timer-banner {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 0.75rem 1rem;
        margin-bottom: 1rem;
        border-radius: 0.65rem;
        border: 1px solid var(--primary-color);
        background-color: var(--secondary-background-color);
        color: var(--text-color);
        font-size: 0.98rem;
    }
    .brand-footer {
        text-align: center;
        font-weight: 700;
        font-size: 1rem;
        letter-spacing: 0.02em;
        color: var(--text-color);
        padding: 0.35rem 0.75rem;
        border-left: 4px solid var(--primary-color);
        border-right: 4px solid var(--primary-color);
        border-radius: 0.4rem;
        background-color: var(--secondary-background-color);
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# --- Header ---
st.title("🎓 Smart Study Quiz Generator")
st.caption(
    "Upload lecture PDFs, note images, or paste study notes to generate"
    " interactive flashcards and timed self-graded quizzes."
)

tab_study, tab_records = st.tabs(
    ["📚 Study & Quiz", "📊 Performance & Records"]
)

# =====================================================================
# TAB 1: STUDY & QUIZ WORKSPACE
# =====================================================================
with tab_study:
  notes_content = ""
  image_bytes = None
  image_mime_type = None
  pdf_uploaded = False

  if st.session_state.input_mode == "Upload PDF / Image":
    uploaded_file = st.file_uploader(
        "Upload your lecture notes (PDF or Image)",
        type=["pdf", "png", "jpg", "jpeg", "webp"],
    )
    if uploaded_file:
      suffix = Path(uploaded_file.name).suffix.lower()
      if suffix == ".pdf":
        pdf_uploaded = True
        with st.spinner("Extracting text from PDF..."):
          notes_content = extract_text_from_pdf(uploaded_file)
        st.success(f"Extracted {len(notes_content):,} characters from PDF.")
      else:
        image_bytes = uploaded_file.getvalue()
        image_mime_type = (
            IMAGE_MIME_TYPES.get(suffix)
            or uploaded_file.type
            or "image/png"
        )
        st.success(f"Loaded note image: {uploaded_file.name}")
        with st.expander("🖼️ Preview Uploaded Image", expanded=False):
          st.image(uploaded_file, width="stretch")
  else:
    notes_content = st.text_area(
        "Paste your notes or textbook paragraph here:",
        height=200,
    )

  if st.button("Lets study", type="primary", width="stretch"):
    if image_bytes is None and len(notes_content.strip()) < 100:
      if pdf_uploaded:
        st.warning(
            f"Extracted only {len(notes_content.strip())} characters from this"
            " PDF (it may be scanned/image-only). Please upload a text-based"
            " PDF, upload note images, or paste text."
        )
      else:
        st.warning(
            "Please upload an image/PDF or provide at least 100 characters of"
            " study material."
        )
    else:
      with st.spinner("AI is analyzing your notes and crafting your quiz..."):
        try:
          st.session_state.study_kit = generate_study_kit(
              notes_text=notes_content,
              num_questions=int(st.session_state.num_questions),
              difficulty=st.session_state.difficulty,
              image_bytes=image_bytes,
              image_mime_type=image_mime_type,
          )
          st.session_state.kit_difficulty = st.session_state.difficulty
          st.session_state.kit_id += 1
          _reset_quiz_attempt()
        except Exception as e:
          st.error(f"Error generating study kit: {e}")

  # --- Display Generated Study Kit ---
  if st.session_state.study_kit:
    kit = st.session_state.study_kit
    st.divider()
    st.subheader(f"📘 {kit.title}")
    st.caption(
        f"Difficulty: **{st.session_state.kit_difficulty}** • Practice"
        f" Questions: **{len(kit.quiz)}** • Flashcards:"
        f" **{len(kit.flashcards)}**"
    )

    tab_quiz, tab_cards = st.tabs(["🧠 Practice Quiz", "🗂️ Flashcards"])

    # SUB-TAB 1: Auto-Graded Timed MCQ Quiz
    with tab_quiz:
      attempt_id = st.session_state.quiz_attempt_id
      total_q = len(kit.quiz)

      # Timer Status Banner
      if st.session_state.quiz_submitted:
        elapsed_final = st.session_state.quiz_elapsed_seconds or 0.0
        st.success(
            f"⏱️ **Attempt Completed in:** `{format_duration(elapsed_final)}`"
            f" ({elapsed_final:.1f}s)"
        )
      elif st.session_state.quiz_start_time is not None:
        _render_live_timer(total_q, attempt_id)
      else:
        st.info(
            "⏱️ **Timer Ready:** Starts automatically as soon as you answer"
            " any question."
        )

      user_answers = {}
      for i, q in enumerate(kit.quiz):
        st.markdown(f"**Q{i+1}. {q.question}**")
        user_answers[i] = st.radio(
            label=f"Select answer for Q{i+1}:",
            options=q.options,
            key=f"q_{attempt_id}_{i}",
            index=None,
            label_visibility="collapsed",
            on_change=_start_timer_if_needed,
            disabled=st.session_state.quiz_submitted,
        )
        st.write("")

      if not st.session_state.quiz_submitted:
        if st.button(
            "Submit & Grade Quiz", type="primary", width="stretch"
        ):
          end_time = time.time()
          start_time = st.session_state.quiz_start_time
          elapsed = (end_time - start_time) if start_time is not None else 0.0

          score = sum(
              1
              for i, q in enumerate(kit.quiz)
              if (user_answers.get(i) or "").strip()
              == q.correct_answer.strip()
          )
          answered_count = sum(
              1 for i in range(total_q) if user_answers.get(i) is not None
          )
          percentage = round((score / total_q) * 100, 1) if total_q else 0.0

          st.session_state.quiz_end_time = end_time
          st.session_state.quiz_elapsed_seconds = elapsed
          st.session_state.quiz_submitted = True

          record = {
              "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
              "study_title": kit.title,
              "difficulty": st.session_state.kit_difficulty,
              "num_questions": total_q,
              "answered_count": answered_count,
              "score": score,
              "percentage": percentage,
              "time_taken_seconds": round(elapsed, 2),
              "time_formatted": format_duration(elapsed),
              "avg_time_per_question": (
                  round(elapsed / total_q, 2) if total_q else 0.0
              ),
          }
          st.session_state.performance_records.append(record)
          save_performance_records(st.session_state.performance_records)
          st.rerun()

      if st.session_state.quiz_submitted:
        score = 0
        st.divider()
        st.markdown("### 📊 Quiz Results")

        for i, q in enumerate(kit.quiz):
          chosen = user_answers.get(i)
          if (chosen or "").strip() == q.correct_answer.strip():
            score += 1
            st.success(f"**Q{i+1}: Correct!** ({chosen})")
          else:
            st.error(
                f"**Q{i+1}: Incorrect.** You chose: `{chosen}` | Correct:"
                f" `{q.correct_answer}`"
            )
          st.info(f"💡 **Explanation:** {q.explanation}")

        percentage = (score / total_q) * 100 if total_q else 0.0
        elapsed_final = st.session_state.quiz_elapsed_seconds or 0.0
        m1, m2, m3 = st.columns(3)
        m1.metric(
            label="Final Score",
            value=f"{score} / {total_q}",
            delta=f"{percentage:.0f}%",
        )
        m2.metric(
            label="Time Taken",
            value=format_duration(elapsed_final),
            delta=f"{elapsed_final:.1f}s total",
        )
        m3.metric(
            label="Avg Time / Question",
            value=f"{(elapsed_final / total_q):.1f}s" if total_q else "0.0s",
        )

        if st.button("🔄 Retake Quiz", width="stretch"):
          _reset_quiz_attempt()
          st.rerun()

    # SUB-TAB 2: Interactive Flashcards with Unrecorded Mini-Quizzes
    with tab_cards:
      st.markdown(
          "### Review key concepts and test yourself on each card (practice"
          " only — not recorded)"
      )
      kit_id = st.session_state.kit_id
      cols = st.columns(2)
      for idx, card in enumerate(kit.flashcards):
        with cols[idx % 2]:
          with st.expander(f"📌 **{card.term}**"):
            st.write(card.definition)
            st.divider()
            st.markdown(f"**⚡ Quick Check:** {card.quick_quiz.question}")
            chosen_fc = st.radio(
                label=f"Flashcard {idx+1} quick check:",
                options=card.quick_quiz.options,
                key=f"fc_{kit_id}_{idx}",
                index=None,
                label_visibility="collapsed",
            )
            if chosen_fc is not None:
              if (
                  chosen_fc.strip()
                  == card.quick_quiz.correct_answer.strip()
              ):
                st.success("✅ **Correct!**")
              else:
                st.error(
                    "❌ **Incorrect.** Correct answer:"
                    f" `{card.quick_quiz.correct_answer}`"
                )
                st.info(f"💡 **Explanation:** {card.quick_quiz.explanation}")


# =====================================================================
# TAB 2: PERFORMANCE & RECORDS
# =====================================================================
with tab_records:
  st.subheader("📈 Quiz Performance & Attempt History")
  records = st.session_state.performance_records

  if not records:
    st.info(
        "No quiz attempts recorded yet. Answer and submit a quiz in the"
        " **Study & Quiz** tab to track your scores and completion times."
    )
  else:
    total_attempts = len(records)
    avg_score = sum(r["percentage"] for r in records) / total_attempts
    best_score = max(r["percentage"] for r in records)
    avg_time = sum(r["time_taken_seconds"] for r in records) / total_attempts

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Attempts", total_attempts)
    c2.metric("Average Accuracy", f"{avg_score:.1f}%")
    c3.metric("Best Accuracy", f"{best_score:.1f}%")
    c4.metric("Average Time", format_duration(avg_time))

    st.divider()

    display_rows = [
        {
            "Attempt": idx,
            "Date & Time": r["timestamp"],
            "Study Topic": r["study_title"],
            "Difficulty": r["difficulty"],
            "Score": f"{r['score']} / {r['num_questions']}",
            "Accuracy (%)": r["percentage"],
            "Time Taken": r["time_formatted"],
            "Seconds": r["time_taken_seconds"],
            "Avg Sec / Q": r["avg_time_per_question"],
        }
        for idx, r in enumerate(reversed(records), start=1)
    ]
    st.dataframe(
        pd.DataFrame(display_rows),
        width="stretch",
        hide_index=True,
    )

    if len(records) >= 2:
      st.markdown("### 📉 Progress Trends")
      chart_df = pd.DataFrame({
          "Attempt #": list(range(1, len(records) + 1)),
          "Accuracy (%)": [r["percentage"] for r in records],
          "Time Taken (s)": [r["time_taken_seconds"] for r in records],
      }).set_index("Attempt #")
      ch1, ch2 = st.columns(2)
      with ch1:
        st.caption("Accuracy (%) per Attempt")
        st.line_chart(chart_df[["Accuracy (%)"]], color="#6BA888")
      with ch2:
        st.caption("Completion Time (seconds) per Attempt")
        st.bar_chart(chart_df[["Time Taken (s)"]], color="#9EC4B0")

    if st.button("🗑️ Clear Performance Records"):
      st.session_state.performance_records = []
      if RECORDS_FILE.exists():
        RECORDS_FILE.unlink()
      st.rerun()


# =====================================================================
# BOTTOM STUDY SETTINGS (MOVED FROM SIDEBAR)
# =====================================================================
st.divider()
with st.container(border=True):
  st.subheader("⚙️ Study Settings")
  s_col1, s_col2, s_col3 = st.columns([1.2, 1.4, 1])

  with s_col1:
    st.radio(
        "Input Source:",
        ["Upload PDF / Image", "Paste Text"],
        key="input_mode",
    )
  with s_col2:
    st.number_input(
        "Number of Quiz Questions",
        min_value=15,
        max_value=30,
        step=1,
        key="num_questions",
    )
  with s_col3:
    st.selectbox(
        "Quiz Difficulty",
        ["Easy", "Medium", "Hard"],
        key="difficulty",
    )

  st.divider()
  st.markdown(
      '<div class="brand-footer">Smart Study Quiz Generator</div>',
      unsafe_allow_html=True,
  )
