from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from datetime import timedelta

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DbSession
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from .config import Settings
from .database import utcnow
from .models import Passkey, Session, WebAuthnChallenge

SESSION_COOKIE = "mybib_session"
ADMIN_USER_ID = b"mybib-admin"
ADMIN_USER_NAME = "admin"
ADMIN_DISPLAY_NAME = "mybib Admin"
RP_NAME = "mybib"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_password(settings: Settings, password: str) -> bool:
    return hmac.compare_digest(password.encode("utf-8"), settings.admin_password.encode("utf-8"))


def create_session(db: DbSession, settings: Settings) -> str:
    token = secrets.token_urlsafe(32)
    now = utcnow()
    db.add(
        Session(
            token_hash=hash_token(token),
            created_at=now,
            expires_at=now + timedelta(hours=settings.session_ttl_hours),
        )
    )
    # Housekeeping: drop expired sessions.
    db.execute(delete(Session).where(Session.expires_at <= now))
    db.commit()
    return token


def set_session_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=SESSION_COOKIE, path="/")


def get_db(request: Request):
    db = request.app.state.SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_session(
    request: Request,
    db: DbSession = Depends(get_db),
) -> Session:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    session = db.get(Session, hash_token(token))
    if session is None or session.expires_at <= utcnow():
        if session is not None:
            db.delete(session)
            db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired")
    return session


def _store_challenge(db: DbSession, settings: Settings, kind: str, challenge: str) -> str:
    challenge_id = secrets.token_urlsafe(24)
    now = utcnow()
    db.execute(delete(WebAuthnChallenge).where(WebAuthnChallenge.expires_at <= now))
    db.add(
        WebAuthnChallenge(
            id=challenge_id,
            kind=kind,
            challenge=challenge,
            expires_at=now + timedelta(seconds=settings.passkey_challenge_ttl_seconds),
        )
    )
    db.commit()
    return challenge_id


def _consume_challenge(db: DbSession, challenge_id: str, kind: str) -> WebAuthnChallenge:
    challenge = db.get(WebAuthnChallenge, challenge_id)
    if challenge is None or challenge.kind != kind or challenge.expires_at <= utcnow():
        if challenge is not None:
            db.delete(challenge)
            db.commit()
        raise HTTPException(status_code=400, detail="Challenge expired or invalid")
    return challenge


def registration_options(db: DbSession, settings: Settings) -> tuple[str, dict]:
    passkeys = db.scalars(select(Passkey)).all()
    exclude = [
        PublicKeyCredentialDescriptor(id=base64url_to_bytes(pk.credential_id)) for pk in passkeys
    ]
    options = generate_registration_options(
        rp_id=settings.rp_id,
        rp_name=RP_NAME,
        user_id=ADMIN_USER_ID,
        user_name=ADMIN_USER_NAME,
        user_display_name=ADMIN_DISPLAY_NAME,
        exclude_credentials=exclude,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED,
            user_verification=UserVerificationRequirement.PREFERRED,
        ),
    )
    challenge = bytes_to_base64url(options.challenge)
    challenge_id = _store_challenge(db, settings, "register", challenge)
    return challenge_id, json.loads(options_to_json(options))


def verify_registration(
    db: DbSession,
    settings: Settings,
    challenge_id: str,
    credential: dict,
    name: str,
) -> Passkey:
    challenge = _consume_challenge(db, challenge_id, "register")
    try:
        verification = verify_registration_response(
            credential=credential,
            expected_challenge=base64url_to_bytes(challenge.challenge),
            expected_rp_id=settings.rp_id,
            expected_origin=settings.origin,
            require_user_presence=True,
            require_user_verification=False,
        )
    except Exception as exc:
        db.delete(challenge)
        db.commit()
        raise HTTPException(status_code=400, detail=f"Passkey verification failed: {exc}") from exc

    credential_id = bytes_to_base64url(verification.credential_id)
    existing = db.scalar(select(Passkey).where(Passkey.credential_id == credential_id))
    if existing is not None:
        db.delete(challenge)
        db.commit()
        raise HTTPException(status_code=409, detail="Passkey already registered")

    passkey = Passkey(
        credential_id=credential_id,
        public_key=verification.credential_public_key,
        sign_count=verification.sign_count,
        name=name.strip() or "Passkey",
        transports=",".join(str(t) for t in credential.get("response", {}).get("transports", [])),
        created_at=utcnow(),
    )
    db.delete(challenge)
    db.add(passkey)
    db.commit()
    db.refresh(passkey)
    return passkey


def authentication_options(db: DbSession, settings: Settings) -> tuple[str, dict]:
    passkeys = db.scalars(select(Passkey)).all()
    allow = [
        PublicKeyCredentialDescriptor(id=base64url_to_bytes(pk.credential_id)) for pk in passkeys
    ]
    options = generate_authentication_options(
        rp_id=settings.rp_id,
        allow_credentials=allow,
        user_verification=UserVerificationRequirement.PREFERRED,
    )
    challenge = bytes_to_base64url(options.challenge)
    challenge_id = _store_challenge(db, settings, "login", challenge)
    return challenge_id, json.loads(options_to_json(options))


def verify_authentication(
    db: DbSession,
    settings: Settings,
    challenge_id: str,
    credential: dict,
) -> Passkey:
    challenge = _consume_challenge(db, challenge_id, "login")
    credential_id = credential.get("id") or credential.get("rawId")
    if not credential_id:
        db.delete(challenge)
        db.commit()
        raise HTTPException(status_code=400, detail="Missing credential id")
    passkey = db.scalar(select(Passkey).where(Passkey.credential_id == credential_id))
    if passkey is None:
        db.delete(challenge)
        db.commit()
        raise HTTPException(status_code=401, detail="Unknown passkey")
    try:
        verification = verify_authentication_response(
            credential=credential,
            expected_challenge=base64url_to_bytes(challenge.challenge),
            expected_rp_id=settings.rp_id,
            expected_origin=settings.origin,
            credential_public_key=bytes(passkey.public_key),
            credential_current_sign_count=passkey.sign_count,
            require_user_verification=False,
        )
    except Exception as exc:
        db.delete(challenge)
        db.commit()
        raise HTTPException(status_code=401, detail=f"Passkey verification failed: {exc}") from exc

    passkey.sign_count = verification.new_sign_count
    passkey.last_used_at = utcnow()
    db.delete(challenge)
    db.commit()
    db.refresh(passkey)
    return passkey
