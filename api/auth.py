"""
Accounts and sign-in.

Accounts are created by an admin; nobody can sign themselves up. People set their own password from a
one-time link, or sign in with a Google account whose verified email matches their CineOps account.

A session is a random token in an HttpOnly cookie. Only its SHA-256 is stored, so sessions can be
listed and ended on the server, and a database leak contains nothing that can be used to sign in.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import secrets
import smtplib
import time
from collections import defaultdict, deque
from datetime import timedelta
from email.message import EmailMessage
from typing import Annotated, Optional

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import StringConstraints
from sqlalchemy import delete, desc, func, select
from starlette.requests import HTTPConnection

from mcp_server.database import AsyncSessionLocal, AuditEvent, AuthSession, AuthToken, User, as_utc, utcnow
from mcp_server.models import Email, In, Name, Out, UserOut, Utc
from mcp_server.permissions import can, permissions_for

logger = logging.getLogger("cineops.auth")
router = APIRouter(tags=["accounts"])

APP_URL = os.getenv("APP_URL", "http://localhost:3000").rstrip("/")
# The path the web app proxies to this API, so the browser only ever talks to one origin.
PUBLIC_API_URL = os.getenv("PUBLIC_API_URL", f"{APP_URL}/backend").rstrip("/")
SECURE_COOKIES = APP_URL.startswith("https://")
COOKIE = "__Host-cineops" if SECURE_COOKIES else "cineops"
SESSION_LIFETIME, SESSION_IDLE = timedelta(days=7), timedelta(hours=24)
INVITE_LIFETIME, RESET_LIFETIME = timedelta(days=7), timedelta(hours=1)
Password = Annotated[str, StringConstraints(min_length=12, max_length=128)]

_hasher = PasswordHasher()
_DUMMY_HASH = _hasher.hash(secrets.token_hex())  # keeps timing equal for unknown emails
_hashing = asyncio.Semaphore(4)  # each Argon2 hash takes 64 MB
_background: set[asyncio.Task] = set()

oauth = OAuth()
GOOGLE_ENABLED = bool(os.getenv("GOOGLE_OAUTH_CLIENT_ID") and os.getenv("GOOGLE_OAUTH_CLIENT_SECRET"))
if GOOGLE_ENABLED:
    oauth.register(
        "google", client_id=os.environ["GOOGLE_OAUTH_CLIENT_ID"],
        client_secret=os.environ["GOOGLE_OAUTH_CLIENT_SECRET"],
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"},
    )


# ─── Building blocks ─────────────────────────────────────────────────
def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def hash_password(password: str) -> str:
    async with _hashing:
        return await asyncio.to_thread(_hasher.hash, password)


async def _password_matches(password: str, stored: Optional[str]) -> bool:
    def verify() -> bool:
        try:
            return _hasher.verify(stored or _DUMMY_HASH, password)
        except (VerificationError, InvalidHashError):
            return False

    async with _hashing:
        return await asyncio.to_thread(verify) and stored is not None


class RateLimit:
    """shortcut: counts live in this process, move to a shared store before running several API instances."""

    def __init__(self, limit: int, seconds: int):
        self.limit, self.seconds = limit, seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now, hits = time.monotonic(), self._hits[key]
        while hits and hits[0] <= now - self.seconds:
            hits.popleft()
        if len(hits) >= self.limit:
            wait = int(hits[0] + self.seconds - now) + 1
            raise HTTPException(429, f"Too many attempts. Try again in {max(1, wait // 60)} minute(s).",
                                headers={"Retry-After": str(wait)})

    def hit(self, key: str) -> None:
        if len(self._hits) > 10_000:
            self._hits = defaultdict(deque, {k: v for k, v in self._hits.items() if v})
            if len(self._hits) > 10_000:
                self._hits.clear()
        self._hits[key].append(time.monotonic())

    def clear(self, key: str) -> None:
        self._hits.pop(key, None)


login_failures = RateLimit(8, 15 * 60)
reset_requests = RateLimit(3, 15 * 60)
ai_requests = RateLimit(40, 10 * 60)


async def audit(user_id: Optional[str], action: str, target_id: Optional[str] = None, **detail) -> None:
    async with AsyncSessionLocal() as db:
        db.add(AuditEvent(user_id=user_id, action=action, target_id=target_id, detail=detail or None))
        await db.commit()


# ─── Who is asking ───────────────────────────────────────────────────
async def session_user(connection: HTTPConnection) -> Optional[User]:
    token = connection.cookies.get(COOKIE)
    if not token:
        return None
    now = utcnow()
    async with AsyncSessionLocal() as db:
        row = (await db.execute(
            select(AuthSession, User).join(User, User.id == AuthSession.user_id)
            .where(AuthSession.id == _digest(token))
        )).first()
        if not row:
            return None
        session, user = row
        if as_utc(session.expires_at) <= now or as_utc(session.last_seen_at) <= now - SESSION_IDLE:
            await db.delete(session)
            await db.commit()
            return None
        if user.disabled_at:
            return None
        if as_utc(session.last_seen_at) < now - timedelta(minutes=5):
            session.last_seen_at = now
            await db.commit()
        return user


async def current_user(request: Request) -> User:
    user = await session_user(request)
    if not user:
        raise HTTPException(401, "Sign in to continue")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require(permission: str):
    async def check(user: CurrentUser) -> User:
        if not can(user.role, permission):
            raise HTTPException(403, "Your role does not allow this")
        return user
    return Depends(check)


async def _start_session(response: Response, user: User) -> None:
    token, now = secrets.token_urlsafe(32), utcnow()
    async with AsyncSessionLocal() as db:
        await db.execute(delete(AuthSession).where(AuthSession.expires_at <= now))
        db.add(AuthSession(id=_digest(token), user_id=user.id, last_seen_at=now, expires_at=now + SESSION_LIFETIME))
        await db.commit()
    response.set_cookie(COOKIE, token, max_age=int(SESSION_LIFETIME.total_seconds()), httponly=True,
                        secure=SECURE_COOKIES, samesite="lax", path="/")


async def _create_link(user: User, lifetime: timedelta, emailed: bool) -> str:
    token = secrets.token_urlsafe(32)
    async with AsyncSessionLocal() as db:
        await db.execute(delete(AuthToken).where(AuthToken.user_id == user.id))
        db.add(AuthToken(id=_digest(token), user_id=user.id, emailed=emailed, expires_at=utcnow() + lifetime))
        await db.commit()
    # After '#', so the token is never sent to a server or written to an access log.
    return f"{APP_URL}/set-password#{token}"


def email_enabled() -> bool:
    return bool(os.getenv("SMTP_HOST") and os.getenv("SMTP_FROM"))


def _send_email(to: str, subject: str, body: str) -> None:
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = os.environ["SMTP_FROM"], to, subject
    message.set_content(body)
    with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587")), timeout=15) as smtp:
        if os.getenv("SMTP_STARTTLS", "true").lower() != "false":
            smtp.starttls()
        if os.getenv("SMTP_USER"):
            smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        smtp.send_message(message)


# ─── Sign-in ─────────────────────────────────────────────────────────
class Me(Out):
    user: UserOut
    permissions: list[str]
    has_password: bool


def _me(user: User) -> Me:
    return Me(user=UserOut.model_validate(user), permissions=permissions_for(user.role),
              has_password=bool(user.password_hash))


class LoginRequest(In):
    email: Email
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


@router.get("/auth/config")
async def auth_config():
    return {"google": GOOGLE_ENABLED, "email": email_enabled()}


@router.post("/auth/login", response_model=Me)
async def login(body: LoginRequest, response: Response):
    login_failures.check(body.email)
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(func.lower(User.email) == body.email))).scalars().first()
    if not await _password_matches(body.password, user.password_hash if user else None) or user.disabled_at:
        login_failures.hit(body.email)
        await audit(user.id if user else None, "login_failed")
        raise HTTPException(401, "That email and password do not match")
    login_failures.clear(body.email)
    await _start_session(response, user)
    await audit(user.id, "login", method="password")
    return _me(user)


@router.post("/auth/logout", status_code=204)
async def logout(request: Request, response: Response):
    if token := request.cookies.get(COOKIE):
        async with AsyncSessionLocal() as db:
            await db.execute(delete(AuthSession).where(AuthSession.id == _digest(token)))
            await db.commit()
    response.delete_cookie(COOKIE, path="/", secure=SECURE_COOKIES, httponly=True, samesite="lax")


@router.get("/auth/google/login")
async def google_login(request: Request):
    if not GOOGLE_ENABLED:
        raise HTTPException(404, "Google sign-in is not set up")
    return await oauth.google.authorize_redirect(request, f"{PUBLIC_API_URL}/auth/google/callback")


@router.get("/auth/google/callback")
async def google_callback(request: Request):
    if not GOOGLE_ENABLED:
        raise HTTPException(404, "Google sign-in is not set up")
    try:
        claims = (await oauth.google.authorize_access_token(request))["userinfo"]
    except (OAuthError, KeyError):
        logger.warning("google sign-in failed", exc_info=True)
        return RedirectResponse(f"{APP_URL}/login?error=google", 303)
    user = await link_google_account(claims)
    if not user:
        return RedirectResponse(f"{APP_URL}/login?error=no_account", 303)
    response = RedirectResponse(f"{APP_URL}/dashboard", 303)
    await _start_session(response, user)
    await audit(user.id, "login", method="google")
    return response


async def link_google_account(claims: dict) -> Optional[User]:
    """Match a Google identity to an existing account. Never creates one."""
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.google_sub == claims["sub"]))).scalars().first()
        if not user and claims.get("email_verified") is True and claims.get("email"):
            user = (await db.execute(
                select(User).where(func.lower(User.email) == claims["email"].lower())
            )).scalars().first()
            if user and user.google_sub:
                return None  # already tied to a different Google account
            if user and not user.disabled_at:
                user.google_sub, user.email_verified_at = claims["sub"], user.email_verified_at or utcnow()
                await db.commit()
        return user if user and not user.disabled_at else None


# ─── Setting and recovering a password ───────────────────────────────
class ForgotRequest(In):
    email: Email


class SetPasswordRequest(In):
    token: Annotated[str, StringConstraints(min_length=20, max_length=100)]
    password: Password


class ChangePasswordRequest(In):
    current_password: Annotated[str, StringConstraints(max_length=128)] = ""
    new_password: Password


@router.post("/auth/forgot-password", status_code=202)
async def forgot_password(body: ForgotRequest):
    """Always gives the same answer, so it cannot be used to find out who has an account."""
    reset_requests.check(body.email)
    reset_requests.hit(body.email)

    async def send() -> None:
        async with AsyncSessionLocal() as db:
            user = (await db.execute(select(User).where(func.lower(User.email) == body.email))).scalars().first()
        if not user or user.disabled_at:
            return
        await audit(user.id, "password_reset_requested")
        link = await _create_link(user, RESET_LIFETIME, emailed=True)
        try:
            await asyncio.to_thread(_send_email, user.email, "Reset your CineOps Guard password",
                                    f"Set a new password within one hour:\n\n{link}\n\n"
                                    "If you did not ask for this, you can ignore this email.")
        except (OSError, smtplib.SMTPException):
            logger.exception("password reset email failed")

    if email_enabled():
        task = asyncio.create_task(send())
        _background.add(task)
        task.add_done_callback(_background.discard)
    return {"message": "If that address has an account, a reset link is on its way."}


@router.post("/auth/set-password", response_model=Me)
async def set_password(body: SetPasswordRequest, response: Response):
    invalid = HTTPException(400, "This link has expired or was already used. Ask for a new one.")
    password_hash = await hash_password(body.password)
    async with AsyncSessionLocal() as db:
        # DELETE ... RETURNING makes the token single-use even if two requests arrive together.
        row = (await db.execute(
            delete(AuthToken).where(AuthToken.id == _digest(body.token))
            .returning(AuthToken.user_id, AuthToken.emailed, AuthToken.expires_at)
        )).first()
        user = await db.get(User, row.user_id) if row else None
        if not user or user.disabled_at or as_utc(row.expires_at) <= utcnow():
            await db.commit()
            raise invalid
        user.password_hash = password_hash
        if row.emailed:
            user.email_verified_at = user.email_verified_at or utcnow()
        await db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
        await db.commit()
    login_failures.clear(user.email)
    await _start_session(response, user)
    await audit(user.id, "password_set")
    return _me(user)


@router.post("/users/{user_id}/invite")
async def invite_user(user_id: str, admin: Annotated[User, require("user:manage")]):
    """A one-time link for setting a password. Emailed when email is set up, otherwise returned to the admin."""
    async with AsyncSessionLocal() as db:
        user = await db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    if user.disabled_at:
        raise HTTPException(409, "This account is deactivated")
    emailed = email_enabled()
    link = await _create_link(user, INVITE_LIFETIME, emailed)
    if emailed:
        try:
            await asyncio.to_thread(_send_email, user.email, "Your CineOps Guard account",
                                    f"{admin.display_name} invited you to CineOps Guard. Set your password "
                                    f"within seven days:\n\n{link}")
        except (OSError, smtplib.SMTPException) as error:
            logger.exception("invite email failed")
            raise HTTPException(502, "The invitation email could not be sent. Check the email settings.") from error
    await audit(admin.id, "user_invited", user_id, emailed=emailed)
    return {"emailed": emailed, "link": None if emailed else link}


# ─── The signed-in person ────────────────────────────────────────────
class ProfileUpdate(In):
    display_name: Name


@router.get("/auth/me", response_model=Me)
async def me(user: CurrentUser):
    return _me(user)


@router.patch("/auth/me", response_model=Me)
async def update_me(body: ProfileUpdate, user: CurrentUser):
    async with AsyncSessionLocal() as db:
        row = await db.get(User, user.id)
        row.display_name = body.display_name
        await db.commit()
    return _me(row)


@router.post("/auth/password", response_model=Me)
async def change_password(body: ChangePasswordRequest, response: Response, user: CurrentUser):
    login_failures.check(user.email)
    if user.password_hash and not await _password_matches(body.current_password, user.password_hash):
        login_failures.hit(user.email)
        raise HTTPException(400, "Your current password is not correct")
    password_hash = await hash_password(body.new_password)
    async with AsyncSessionLocal() as db:
        row = await db.get(User, user.id)
        row.password_hash = password_hash
        await db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
        await db.commit()
    await _start_session(response, row)
    await audit(user.id, "password_changed")
    return _me(row)


class SessionOut(Out):
    created_at: Utc
    last_seen_at: Utc
    current: bool


@router.get("/auth/sessions", response_model=list[SessionOut])
async def list_sessions(request: Request, user: CurrentUser):
    current = _digest(request.cookies[COOKIE])
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(select(AuthSession).where(
            AuthSession.user_id == user.id, AuthSession.expires_at > utcnow()
        ).order_by(desc(AuthSession.last_seen_at)))).scalars().all()
    return [SessionOut(created_at=s.created_at, last_seen_at=s.last_seen_at, current=s.id == current) for s in rows]


@router.delete("/auth/sessions", status_code=204)
async def end_other_sessions(request: Request, user: CurrentUser):
    async with AsyncSessionLocal() as db:
        await db.execute(delete(AuthSession).where(
            AuthSession.user_id == user.id, AuthSession.id != _digest(request.cookies[COOKIE])))
        await db.commit()
    await audit(user.id, "other_sessions_ended")


class AuditOut(Out):
    id: str
    action: str
    target_id: Optional[str]
    detail: Optional[dict]
    created_at: Utc
    user_name: Optional[str] = None


@router.get("/audit-events", response_model=list[AuditOut], dependencies=[require("system:view")])
async def list_audit_events(limit: int = 100):
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(
            select(AuditEvent, User.display_name).outerjoin(User, User.id == AuditEvent.user_id)
            .order_by(desc(AuditEvent.created_at)).limit(max(1, min(limit, 500)))
        )).all()
    return [AuditOut(id=e.id, action=e.action, target_id=e.target_id, detail=e.detail, created_at=e.created_at,
                     user_name=name) for e, name in rows]


# ─── The first admin ─────────────────────────────────────────────────
async def save_admin(email: str, password: str, name: str = "Administrator") -> None:
    if len(password) < 12:
        raise ValueError("The admin password must have at least 12 characters")
    password_hash = await hash_password(password)
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(func.lower(User.email) == email.lower()))).scalars().first()
        if not user:
            user = User(email=email.lower(), display_name=name)
            db.add(user)
        user.role, user.password_hash, user.disabled_at = "admin", password_hash, None
        await db.commit()
    await audit(user.id, "admin_created")


async def bootstrap_admin() -> None:
    """Create the first admin from ADMIN_EMAIL and ADMIN_PASSWORD. Does nothing once one can sign in."""
    async with AsyncSessionLocal() as db:
        ready = (await db.execute(select(User.id).where(
            User.role == "admin", User.disabled_at.is_(None),
            User.password_hash.is_not(None) | User.google_sub.is_not(None),
        ).limit(1))).first()
    if ready:
        return
    email, password = os.getenv("ADMIN_EMAIL"), os.getenv("ADMIN_PASSWORD")
    if email and password:
        await save_admin(email, password)
        logger.info("created the first admin from ADMIN_EMAIL")
    else:
        logger.warning("No admin can sign in yet. Run `python -m api.create_admin`, "
                       "or set ADMIN_EMAIL and ADMIN_PASSWORD.")
