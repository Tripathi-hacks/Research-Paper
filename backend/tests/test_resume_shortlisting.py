from app.ai_engine.matching.resume_shortlisting import ResumeDocument, shortlist_resumes
import pymupdf
from fastapi.testclient import TestClient

from app.main import app


def _image_only_pdf(text: str) -> bytes:
    source = pymupdf.open()
    source_page = source.new_page()
    source_page.insert_text((72, 100), text, fontsize=24)
    pixmap = source_page.get_pixmap(matrix=pymupdf.Matrix(3, 3), alpha=False)

    scanned = pymupdf.open()
    scanned_page = scanned.new_page(width=source_page.rect.width, height=source_page.rect.height)
    scanned_page.insert_image(scanned_page.rect, stream=pixmap.tobytes("png"))
    result = scanned.tobytes()
    scanned.close()
    source.close()
    return result


def test_shortlisting_ranks_relevant_resume_first() -> None:
    resumes = [
        ResumeDocument(
            name="python-candidate.txt",
            text="python fastapi sqlalchemy postgresql react docker aws",
        ),
        ResumeDocument(
            name="marketing-candidate.txt",
            text="marketing sales copywriting social media",
        ),
    ]
    ranked = shortlist_resumes(
        resumes,
        "python fastapi sqlalchemy postgresql backend aws",
        top_k=2,
        alpha=0.6,
    )

    assert ranked[0]["resume_name"] == "python-candidate.txt"
    assert "python" in ranked[0]["matched_skills"]
    assert 0 <= ranked[0]["dense_score"] <= 1
    assert "tfidf_score" in ranked[0]
    assert ranked[1]["resume_name"] == "marketing-candidate.txt"


def test_scanned_pdf_uses_local_ocr() -> None:
    from app.ai_engine.matching.resume_shortlisting import parse_uploaded_resume

    resume = parse_uploaded_resume(
        "scanned-resume.pdf",
        "application/pdf",
        _image_only_pdf("Python FastAPI backend engineer"),
    )

    assert resume.ocr_pages == 1
    assert "python" in resume.text
    assert "fastapi" in resume.text


def test_text_pdf_does_not_use_ocr() -> None:
    from app.ai_engine.matching.resume_shortlisting import parse_uploaded_resume

    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 100), "Python backend engineer")

    resume = parse_uploaded_resume("resume.pdf", "application/pdf", document.tobytes())

    assert resume.ocr_pages == 0
    assert "python" in resume.text
    document.close()


def test_bulk_shortlist_api_accepts_multiple_resumes() -> None:
    client = TestClient(app)
    response = client.post(
        "/api/v1/resumes/shortlist",
        data={
            "job_description": "Python FastAPI PostgreSQL backend engineer",
            "top_k": "10",
            "alpha": "0.6",
        },
        files=[
            ("files", ("backend.txt", b"Python FastAPI PostgreSQL backend developer", "text/plain")),
            ("files", ("design.txt", b"Graphic design branding typography", "text/plain")),
        ],
    )

    assert response.status_code == 200
    result = response.json()
    assert result["resume_count"] == 2
    assert result["ranked_candidates"][0]["resume_name"] == "backend.txt"


def test_semantic_similarity_ranks_related_experience() -> None:
    resumes = [
        ResumeDocument(
            name="web-services.txt",
            text="built and maintained backend APIs and web services using FastAPI and Python",
        ),
        ResumeDocument(
            name="marketing.txt",
            text="created marketing campaigns and analyzed customer engagement data",
        ),
    ]

    ranked = shortlist_resumes(
        resumes,
        "server-side engineer to develop HTTP services and API endpoints",
        top_k=2,
        alpha=1,
    )

    assert ranked[0]["resume_name"] == "web-services.txt"
