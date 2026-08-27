from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from .. import models
from ..schemas import ArtifactOut

router = APIRouter(prefix="/artifacts", tags=["artifacts"])


@router.get("/{artifact_id}", response_model=ArtifactOut)
def get_artifact(artifact_id: str, db: Session = Depends(get_db)):
    artifact = db.get(models.Artifact, artifact_id)
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    return artifact


@router.get("/session/{session_id}", response_model=list[ArtifactOut])
def list_session_artifacts(session_id: str, db: Session = Depends(get_db)):
    return (
        db.query(models.Artifact)
        .filter(models.Artifact.session_id == session_id)
        .order_by(models.Artifact.created_at.desc())
        .all()
    )
