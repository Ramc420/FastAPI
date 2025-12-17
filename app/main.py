import asyncio
from datetime import datetime
from fastapi import FastAPI, Depends, HTTPException, Path
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.database import engine, Base, get_db
from app.models import User
from app.schemas import Token, AnalyzeResponse
from app.utils import *


Base.metadata.create_all(bind=engine)
app = FastAPI(title="Trade Opportunities API", version="1.0")
SectorType = Path(..., min_length=2, max_length=50, regex=r"^[A-Za-z ]+$")


@app.post("/token", response_model=Token)
def login(form: OAuth2PasswordRequestForm = Depends(),db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == form.username).first()
    if not user or user.password != form.password:
        raise HTTPException(status_code=400, detail="Invalid credentials")
    token = create_access_token({"sub": user.username})
    return {"access_token": token, "token_type": "bearer"}


@app.get("/analyze/{sector}", dependencies=[])
async def analyze(sector: str = SectorType, user=Depends(get_current_user), db: Session = Depends(get_db)):
    check_rate_limit(user.username, db)
    query = f"{sector} india market news"
    snippets = await fetch_snippets(query)
    analysis = analyze_with_llm("\n".join(s["title"] for s in snippets))
    markdown = build_markdown(sector, snippets, analysis)
    return AnalyzeResponse(sector=sector,report_markdown=markdown,generated_at=datetime.utcnow())


@app.get("/health")
def health():
    return {"status": "ok"}
