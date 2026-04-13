import sqlite3
from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel

DB_PATH = "users.db"


# =========================
# INIT DB
# =========================
def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE,
                password TEXT
            )
        """)
        conn.commit()


init_db()


# =========================
# MODELS
# =========================
class UserSignup(BaseModel):
    email: str
    password: str


class UserSignin(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserProfile(BaseModel):
    id: int
    email: str
    is_active: bool = True


# =========================
# AUTH MANAGER
# =========================
class AuthManager:

    async def signup(self, user_data: UserSignup, request: Request):
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()

            try:
                cursor.execute(
                    "INSERT INTO users (email, password) VALUES (?, ?)",
                    (user_data.email, user_data.password)
                )
                conn.commit()
            except:
                raise HTTPException(status_code=400, detail="User already exists")

        return TokenResponse(access_token=user_data.email)


    async def signin(self, user_data: UserSignin, request: Request):
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()

            cursor.execute(
                "SELECT id, email FROM users WHERE email=? AND password=?",
                (user_data.email, user_data.password)
            )

            user = cursor.fetchone()

            if not user:
                raise HTTPException(status_code=401, detail="Invalid credentials")

        return TokenResponse(access_token=user_data.email)


auth_manager = AuthManager()


# =========================
# DEPENDENCIES
# =========================
def get_current_user(request: Request):
    token = request.headers.get("Authorization")

    if not token:
        raise HTTPException(status_code=401, detail="Not logged in")

    email = token.replace("Bearer ", "")

    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, email FROM users WHERE email=?", (email,))
        user = cursor.fetchone()

        if not user:
            raise HTTPException(status_code=401, detail="Invalid user")

    return UserProfile(id=user[0], email=user[1])


def get_current_active_user(user: UserProfile = Depends(get_current_user)):
    return user


# =========================
# DUMMY MIDDLEWARE
# =========================
class SecurityMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        await self.app(scope, receive, send)