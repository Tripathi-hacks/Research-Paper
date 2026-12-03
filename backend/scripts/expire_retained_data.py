from datetime import datetime, timedelta, timezone

from sqlalchemy import case, update
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import SessionLocal
from app.models.proctoring import ProctoringEvent
from app.models.recruitment import Application


def expire_retained_data(
    db: Session, settings: Settings, now: datetime | None = None
) -> tuple[int, int]:
    now = now or datetime.now(timezone.utc)
    resume_cutoff = now - timedelta(days=settings.resume_text_retention_days)
    event_cutoff = now - timedelta(days=settings.data_retention_days)
    resume_result = db.execute(
        update(Application)
        .where(Application.created_at < resume_cutoff, Application.resume_text != "")
        .values(resume_text="")
    )
    event_result = db.execute(
        update(ProctoringEvent)
        .where(ProctoringEvent.event_timestamp < event_cutoff)
        .values(
            event_description="Expired by configured retention policy",
            technical_error=case(
                (
                    ProctoringEvent.technical_error.is_not(None),
                    "Technical error details redacted by retention policy",
                ),
                else_=None,
            ),
        )
    )
    return resume_result.rowcount or 0, event_result.rowcount or 0


def main() -> None:
    settings = get_settings()
    with SessionLocal.begin() as db:
        cleared_resumes, redacted_events = expire_retained_data(db, settings)

    print(
        f"Cleared extracted text for {cleared_resumes} applications; "
        f"redacted {redacted_events} old proctoring events."
    )


if __name__ == "__main__":
    main()
