from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas import Token, UserCreate, UserOut
from app.core.deps import audit, get_current_user, require_role
from app.core.security import create_access_token, hash_password, verify_password
from app.db.models import User
from app.db.session import get_db

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=Token)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.execute(select(User).where(User.email == form.username.lower().strip())).scalar_one_or_none()
    if not user or not user.is_active or not verify_password(form.password, user.password_hash):
        audit(db, None, "login_failed", email=form.username[:200])
        db.commit()
        raise HTTPException(401, "Incorrect email or password")
    audit(db, user, "login")
    db.commit()
    return Token(access_token=create_access_token(user.id, user.role), user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), _: User = Depends(require_role("admin"))):
    return db.execute(select(User).order_by(User.id)).scalars().all()


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, db: Session = Depends(get_db), admin: User = Depends(require_role("admin"))):
    email = body.email.lower().strip()
    if db.execute(select(User).where(User.email == email)).first():
        raise HTTPException(409, "Email already exists")
    u = User(name=body.name, email=email, password_hash=hash_password(body.password), role=body.role)
    db.add(u)
    db.flush()
    audit(db, admin, "user_created", new_user_id=u.id, role=u.role)
    db.commit()
    return u
