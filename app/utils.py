import httpx
from bs4 import BeautifulSoup
import os
from datetime import datetime, timedelta
from jose import jwt, JWTError
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, UserSession

# -------------------- CONFIG --------------------

SECRET_KEY = os.getenv("SECRET_KEY", "simple_secret_key")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

RATE_LIMIT_CAPACITY = 5
RATE_LIMIT_REFILL_SECONDS = 60

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/token")

# -------------------- AUTH --------------------

def create_access_token(data: dict, expires_delta: timedelta | None = None):
    payload = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    payload.update({"exp": expire})
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(token: str = Depends(oauth2_scheme),db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")
        if not username:
            raise HTTPException(status_code=401, detail="Invalid token")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user

# -------------------- RATE LIMIT --------------------

def get_or_create_session(username: str, db: Session):
    session = db.query(UserSession).filter(UserSession.username == username).first()
    if not session:
        session = UserSession(username=username,requests_left=RATE_LIMIT_CAPACITY,last_refill=datetime.utcnow())
        db.add(session)
        db.commit()
        db.refresh(session)
    return session


def check_rate_limit(username: str, db: Session):
    session = get_or_create_session(username, db)
    now = datetime.utcnow()
    elapsed = (now - session.last_refill).seconds
    if elapsed >= RATE_LIMIT_REFILL_SECONDS:
        session.requests_left = RATE_LIMIT_CAPACITY
        session.last_refill = now

    if session.requests_left <= 0:
        raise HTTPException(status_code=429, detail="Too many requests")

    session.requests_left -= 1
    db.commit()

# -------------------- SCRAPING --------------------


async def fetch_snippets(query: str, limit: int = 5):
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.post("https://html.duckduckgo.com/html/", data={"q": query})
            r.raise_for_status()
    except Exception:
        return []  

    soup = BeautifulSoup(r.text, "html.parser")
    return [{"title": link.get_text(strip=True),"href": link.get("href", ""),"snippet": ""} for link in soup.select("a.result__a")[:limit]]


# -------------------- ANALYSIS --------------------

def analyze_with_llm(text: str) -> str:
    lines = text.split("\n")
    return (+ "\n".join(lines[:5]))


def build_markdown(sector: str, snippets: list, analysis: str) -> str:
    md = [
        f"# Market Analysis — {sector.title()}",
        f"_Generated at: {datetime.utcnow().isoformat()}Z_",
        "",
        "## Market Snippets"
    ]

    for i, s in enumerate(snippets, 1):
        md.append(f"### {i}. {s['title']}")
        md.append(f"- URL: {s['href']}")

    md.extend([
        "",
        "## LLM Analysis",
        analysis
    ])

    return "\n".join(md)
