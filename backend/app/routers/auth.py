from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DbSession

from ..config import Settings
from ..models import Passkey, Session
from ..schemas import (
    AuthStatus,
    ChallengeResponse,
    LoginRequest,
    Message,
    PasskeyLoginVerifyRequest,
    PasskeyRead,
    PasskeyRegisterVerifyRequest,
)
from ..security import (
    SESSION_COOKIE,
    authentication_options,
    clear_session_cookie,
    create_session,
    get_current_session,
    get_db,
    hash_token,
    registration_options,
    set_session_cookie,
    verify_authentication,
    verify_password,
    verify_registration,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _has_passkeys(db: DbSession) -> bool:
    return db.scalar(select(Passkey.id).limit(1)) is not None


def _authenticated(request: Request, db: DbSession) -> bool:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return False
    session = db.get(Session, hash_token(token))
    return session is not None


@router.get("/status", response_model=AuthStatus)
def auth_status(request: Request, db: DbSession = Depends(get_db)) -> AuthStatus:
    settings: Settings = request.app.state.settings
    authenticated = _authenticated(request, db)
    return AuthStatus(
        authenticated=authenticated,
        password_configured=bool(settings.admin_password),
        has_passkeys=_has_passkeys(db),
    )


@router.post("/login", response_model=AuthStatus)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: DbSession = Depends(get_db),
) -> AuthStatus:
    settings: Settings = request.app.state.settings
    if not verify_password(settings, payload.password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid password")
    token = create_session(db, settings)
    set_session_cookie(response, settings, token)
    return AuthStatus(authenticated=True, has_passkeys=_has_passkeys(db))


@router.post("/logout", response_model=Message)
def logout(
    request: Request,
    response: Response,
    db: DbSession = Depends(get_db),
    _session: Session = Depends(get_current_session),
) -> Message:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        db.execute(delete(Session).where(Session.token_hash == hash_token(token)))
        db.commit()
    clear_session_cookie(response)
    return Message(message="Logged out")


@router.get("/passkeys", response_model=list[PasskeyRead])
def list_passkeys(
    db: DbSession = Depends(get_db),
    _session: Session = Depends(get_current_session),
) -> list[Passkey]:
    return list(db.scalars(select(Passkey).order_by(Passkey.created_at)).all())


@router.delete("/passkeys/{passkey_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_passkey(
    passkey_id: int,
    db: DbSession = Depends(get_db),
    _session: Session = Depends(get_current_session),
) -> Response:
    passkey = db.get(Passkey, passkey_id)
    if passkey is None:
        raise HTTPException(status_code=404, detail="Passkey not found")
    db.delete(passkey)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/passkeys/register/options", response_model=ChallengeResponse)
def passkey_register_options(
    request: Request,
    db: DbSession = Depends(get_db),
    _session: Session = Depends(get_current_session),
) -> ChallengeResponse:
    settings: Settings = request.app.state.settings
    challenge_id, options = registration_options(db, settings)
    return ChallengeResponse(challenge_id=challenge_id, options=options)


@router.post("/passkeys/register/verify", response_model=PasskeyRead)
def passkey_register_verify(
    payload: PasskeyRegisterVerifyRequest,
    request: Request,
    db: DbSession = Depends(get_db),
    _session: Session = Depends(get_current_session),
) -> Passkey:
    settings: Settings = request.app.state.settings
    return verify_registration(db, settings, payload.challenge_id, payload.credential, payload.name)


@router.post("/passkeys/login/options", response_model=ChallengeResponse)
def passkey_login_options(request: Request, db: DbSession = Depends(get_db)) -> ChallengeResponse:
    settings: Settings = request.app.state.settings
    if not _has_passkeys(db):
        raise HTTPException(status_code=400, detail="No passkeys registered")
    challenge_id, options = authentication_options(db, settings)
    return ChallengeResponse(challenge_id=challenge_id, options=options)


@router.post("/passkeys/login/verify", response_model=AuthStatus)
def passkey_login_verify(
    payload: PasskeyLoginVerifyRequest,
    request: Request,
    response: Response,
    db: DbSession = Depends(get_db),
) -> AuthStatus:
    settings: Settings = request.app.state.settings
    verify_authentication(db, settings, payload.challenge_id, payload.credential)
    token = create_session(db, settings)
    set_session_cookie(response, settings, token)
    return AuthStatus(authenticated=True, has_passkeys=True)
