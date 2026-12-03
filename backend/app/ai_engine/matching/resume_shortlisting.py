import re
from dataclasses import dataclass
from functools import lru_cache
import logging
import os
from pathlib import Path
import shutil

import numpy as np
import pymupdf
from docx import Document
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.core.config import get_settings


logger = logging.getLogger(__name__)

DEFAULT_SKILLS = [
    "python", "java", "c++", "c#", "javascript", "typescript", "sql", "mysql",
    "postgresql", "mongodb", "oracle", "react", "angular", "node.js", "express",
    "docker", "kubernetes", "aws", "azure", "gcp", "git", "linux",
    "machine learning", "deep learning", "nlp", "pandas", "numpy",
    "scikit-learn", "tensorflow", "pytorch", "rest api", "html", "css",
]


@dataclass
class ResumeDocument:
    name: str
    text: str
    ocr_pages: int = 0


class SentenceEncoderUnavailable(RuntimeError):
    """Raised when the configured semantic model cannot be loaded."""


class ResumeOCRUnavailable(RuntimeError):
    """Raised when OCR is required but the local OCR engine is unavailable."""


class ResumeOCRProcessingError(RuntimeError):
    """Raised when the local OCR engine cannot process a PDF page."""


class ResumeOCRPageLimitExceeded(ValueError):
    """Raised when a PDF exceeds the configured OCR page limit."""


@lru_cache(maxsize=2)
def get_sentence_encoder(model_name: str) -> SentenceTransformer:
    try:
        return SentenceTransformer(model_name)
    except (OSError, RuntimeError, ValueError) as exc:
        logger.exception("Could not load Sentence-Transformer model %s", model_name)
        raise SentenceEncoderUnavailable(
            f"Could not load semantic model '{model_name}'. Check model access or local cache."
        ) from exc


def clean_text(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9+#.\s-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_skills(text: str, lexicon: list[str] | None = None) -> list[str]:
    text_lower = text.lower()
    skills: list[str] = []
    for skill in lexicon or DEFAULT_SKILLS:
        pattern = r"(?<![a-z0-9+#])" + re.escape(skill.lower()) + r"(?![a-z0-9+#])"
        if re.search(pattern, text_lower):
            skills.append(skill)
    return sorted(set(skills))


def _ensure_tesseract_on_path() -> bool:
    if shutil.which("tesseract"):
        return True
    if os.name == "nt":
        install_dir = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tesseract-OCR"
        executable = install_dir / "tesseract.exe"
        if executable.is_file():
            os.environ["PATH"] = str(install_dir) + os.pathsep + os.environ.get("PATH", "")
            return shutil.which("tesseract") is not None
    return False


def parse_uploaded_resume(filename: str, content_type: str, data: bytes) -> ResumeDocument:
    ocr_pages = 0
    if filename.lower().endswith(".pdf") or content_type == "application/pdf":
        settings = get_settings()
        page_texts = []
        with pymupdf.open(stream=data, filetype="pdf") as document:
            for page in document:
                page_text = page.get_text()
                if page_text.strip():
                    page_texts.append(page_text)
                    continue
                if not settings.resume_ocr_enabled:
                    raise ResumeOCRUnavailable("Scanned PDF requires OCR, which is disabled by configuration.")
                ocr_pages += 1
                if ocr_pages > settings.resume_ocr_max_pages:
                    raise ResumeOCRPageLimitExceeded(
                        f"PDF exceeds the limit of {settings.resume_ocr_max_pages} scanned pages for OCR."
                    )
                if not _ensure_tesseract_on_path():
                    raise ResumeOCRUnavailable(
                        "Scanned PDF requires Tesseract OCR. Install Tesseract and ensure English language data is available."
                    )
                try:
                    text_page = page.get_textpage_ocr(
                        language="eng",
                        dpi=settings.resume_ocr_dpi,
                        full=True,
                    )
                    page_texts.append(page.get_text("text", textpage=text_page))
                except (OSError, RuntimeError) as exc:
                    logger.exception("Local OCR could not process a PDF page")
                    raise ResumeOCRProcessingError(
                        "Unable to read a scanned PDF page with local OCR. Check the Tesseract installation and language data."
                    ) from exc
        text = "\n".join(page_texts)
    elif filename.lower().endswith(".docx") or content_type in {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    }:
        from io import BytesIO

        document = Document(BytesIO(data))
        text = "\n".join(
            paragraph.text
            for paragraph in document.paragraphs
            if paragraph.text.strip()
        )
    elif filename.lower().endswith((".txt", ".md")) or content_type.startswith("text/"):
        text = data.decode("utf-8", errors="replace")
    else:
        raise ValueError(f"Unsupported resume format: {filename}")
    cleaned = clean_text(text)
    if not cleaned:
        raise ValueError(f"Resume contains no readable text: {filename}")
    return ResumeDocument(name=filename, text=cleaned, ocr_pages=ocr_pages)


def shortlist_resumes(
    resumes: list[ResumeDocument],
    job_description: str,
    top_k: int = 10,
    alpha: float = 0.6,
) -> list[dict]:
    if not resumes:
        return []
    job_text = clean_text(job_description)
    if not job_text:
        raise ValueError("Job description must contain readable text")

    corpus = [resume.text for resume in resumes]
    model_name = get_settings().sentence_transformer_model
    encoder = get_sentence_encoder(model_name)
    embeddings = encoder.encode(
        corpus + [job_text],
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
        batch_size=32,
    )
    dense_scores = embeddings[:-1] @ embeddings[-1]

    vectorizer = TfidfVectorizer(stop_words="english", max_features=10000)
    resume_matrix = vectorizer.fit_transform(corpus)
    job_vector = vectorizer.transform([job_text])
    tfidf_scores = cosine_similarity(job_vector, resume_matrix).flatten()

    tokenized_corpus = [document.split() for document in corpus]
    bm25 = BM25Okapi(tokenized_corpus)
    bm25_raw = bm25.get_scores(job_text.split())
    bm25_scores = (
        (bm25_raw - bm25_raw.min()) / (bm25_raw.max() - bm25_raw.min())
        if bm25_raw.max() - bm25_raw.min() > 0
        else np.zeros_like(bm25_raw)
    )
    hybrid_scores = alpha * dense_scores + (1 - alpha) * bm25_scores

    job_skills = set(extract_skills(job_text))
    ranked_indices = np.argsort(-hybrid_scores)[: min(top_k, len(resumes))]
    results: list[dict] = []
    for rank, index in enumerate(ranked_indices, start=1):
        resume = resumes[int(index)]
        resume_skills = set(extract_skills(resume.text))
        matched = sorted(resume_skills & job_skills)
        missing = sorted(job_skills - resume_skills)
        coverage = len(matched) / len(job_skills) if job_skills else 0.0
        results.append(
            {
                "rank": rank,
                "resume_name": resume.name,
                "hybrid_score": round(float(hybrid_scores[index]), 4),
                "dense_score": round(float(dense_scores[index]), 4),
                "tfidf_score": round(float(tfidf_scores[index]), 4),
                "bm25_score": round(float(bm25_scores[index]), 4),
                "skill_coverage": round(coverage, 4),
                "matched_skills": matched,
                "missing_skills": missing,
                "ocr_pages": resume.ocr_pages,
            }
        )
    return results
