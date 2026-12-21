"""Opaque sessions. Only hashes of bearer tokens are stored."""
import asyncio
import hashlib
import hmac
import os
import re
import secrets
import sqlite3

from storage import Problem, now
from intelligence import banned


def digest(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=2, maxmem=64*1024*1024)


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(request, required=True):
    token = request.headers.get("Authorization", "")
    if token.startswith("Bearer "):
        row = request.app["store"].db.execute("""SELECT u.id,u.name,u.email,u.role
            FROM users u JOIN sessions s ON u.id=s.user WHERE s.token=? AND expires>?""",
            (token_hash(token[7:]), now())).fetchone()
        if row:
            return dict(row)
    if required:
        raise Problem(401, "Please sign in again.")


def bootstrap(db):
    email, password = os.getenv("ADMIN_EMAIL","").lower().strip(), os.getenv("ADMIN_PASSWORD","")
    if email and password:
        if len(password) < 12:
            raise ValueError("ADMIN_PASSWORD needs at least 12 characters")
        salt = secrets.token_bytes(16)
        with db.transaction():
            db.db.execute("""INSERT INTO users(email,name,salt,digest,role) VALUES(?,'Admin',?,?,'admin')
                ON CONFLICT(email) DO UPDATE SET role='admin',salt=excluded.salt,digest=excluded.digest""",
                (email, salt, digest(password,salt)))
            db.db.execute("DELETE FROM sessions WHERE user=(SELECT id FROM users WHERE email=?)", (email,))


async def authenticate(app, data, signup):
    db = app["store"].db
    email = data.get("email")
    pwd = data.get("password")
    if not isinstance(email,str) or len(email)>254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",email.strip()):
        raise Problem(400, "Enter a valid email address.")
    email = email.strip().lower()
    if not isinstance(pwd,str) or not 8 <= len(pwd) <= 256:
        raise Problem(400, "Password must be 8–256 characters.")
    row = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    salt = secrets.token_bytes(16) if signup or not row else row["salt"]
    async with app["hashers"]:
        hashed = await asyncio.to_thread(digest, pwd, salt)
    if signup:
        name = data.get("name")
        if not isinstance(name,str) or not 1 <= len(name.strip()) <= 36 or banned(name):
            raise Problem(400, "Use a display name of 1–36 appropriate characters.")
        try:
            db.execute("INSERT INTO users(email,name,salt,digest,role) VALUES(?,?,?,?,'fan')",
                       (email, name.strip(), salt, hashed))
        except sqlite3.IntegrityError:
            raise Problem(409, "Email already registered. Sign in instead.")
    elif not row or not hmac.compare_digest(row["digest"],hashed):
        raise Problem(401, "Incorrect email or password.")
    user = dict(db.execute("SELECT id,email,name,role FROM users WHERE email=?", (email,)).fetchone())
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE expires<=?", (now(),))
    db.execute("INSERT INTO sessions VALUES(?,?,?)", (token_hash(token),user["id"],now()+7*86400000))
    return dict(token=token, user=user)
