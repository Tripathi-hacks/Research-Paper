from app.ai_engine.matching.resume_shortlisting import (
    DEFAULT_SKILLS,
    SentenceEncoderUnavailable,
    extract_skills,
    get_sentence_encoder,
)
from app.core.config import get_settings


def build_interview_questions(job_description: str, selected_skills: list[str] | None = None) -> list[dict]:
    skills = selected_skills or extract_skills(job_description)
    if not skills:
        skills = ["role-specific experience"]
    allowed = {skill.lower(): skill for skill in DEFAULT_SKILLS}
    normalized = [allowed.get(skill.lower(), skill.strip()) for skill in skills if skill.strip()]
    unique_skills = list(dict.fromkeys(normalized))[:5]
    return [
        {
            "skill": skill,
            "prompt": (
                f"Describe a project where you used {skill} to solve a specific problem. "
                "What was your role, what trade-offs did you consider, and what was the outcome?"
            ),
            "evaluation_guide": (
                f"Hands-on {skill} experience; a clear problem and personal contribution; "
                "sound reasoning or trade-offs; a concrete result and reflection."
            ),
        }
        for skill in unique_skills
    ]


def assess_interview_answer(answer_text: str, evaluation_guide: str) -> tuple[float, str]:
    model_name = get_settings().sentence_transformer_model
    encoder = get_sentence_encoder(model_name)
    embeddings = encoder.encode(
        [answer_text, evaluation_guide],
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    score = max(0.0, min(1.0, float(embeddings[0] @ embeddings[1])))
    if score >= 0.65:
        feedback = "The response is semantically aligned with the evaluation guide. A human interviewer should verify its evidence and depth."
    elif score >= 0.4:
        feedback = "The response has partial semantic alignment. Ask a follow-up question and review the specific evidence."
    else:
        feedback = "The response has low semantic alignment with the guide. This is not a hiring decision; review context and allow clarification."
    return round(score, 4), feedback


__all__ = ["SentenceEncoderUnavailable", "assess_interview_answer", "build_interview_questions"]
