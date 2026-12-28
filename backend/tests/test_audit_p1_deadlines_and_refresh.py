import concurrent.futures
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.adapters.email import EmailMessage, EmailSendResult
from app.core.deps import get_email_provider
from app.core.rate_limit import rate_limiter
from app.core.security import hash_token
from app.database.session import get_session_factory
from app.main import app
from app.models.audit import AuditLog
from app.models.auth import AuthToken
from app.models.enums import TokenType, UserRole, VerificationClaimType, VerificationStatus
from app.models.organization import Organization
from app.models.user import User, UserRoleGrant
from app.models.verification import VerificationClaim

IST = timezone(timedelta(hours=5, minutes=30))


class NoOpEmail:
    def send(self, message: EmailMessage) -> EmailSendResult:
        return EmailSendResult(provider="noop", message_id="noop")


@pytest.fixture(autouse=True)
def _deps():
    app.dependency_overrides[get_email_provider] = lambda: NoOpEmail()
    rate_limiter.reset()
    yield
    app.dependency_overrides.pop(get_email_provider, None)


def _reg_login(client: TestClient, role: str, name: str, make_admin: bool = False) -> tuple[str, uuid.UUID, dict, str, str]:
    email = f"auditf_{uuid.uuid4().hex[:10]}@example.com"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": "StrongPassword123",
            "initial_role": role,
            "accept_terms": True,
            "accept_privacy_policy": True,
        },
    )
    assert reg.status_code == 201, reg.text
    uid = uuid.UUID(reg.json()["id"])
    with get_session_factory()() as db:
        u = db.get(User, uid)
        u.is_email_verified = True
        if make_admin:
            db.add(UserRoleGrant(user_id=uid, role=UserRole.PLATFORM_ADMIN.value))
        db.commit()
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword123"})
    assert login.status_code == 200
    csrf = client.cookies.get("ac_csrf_token") or ""
    refresh = client.cookies.get("ac_refresh_token") or ""
    return email, uid, {"Authorization": f"Bearer {login.json()['access_token']}"}, csrf, refresh


def _cleanup(emails: list[str]) -> None:
    with get_session_factory()() as db:
        users = db.scalars(select(User).where(User.email.in_(emails))).all()
        if not users:
            return
        uids = [u.id for u in users]
        db.execute(delete(Organization).where(Organization.created_by_user_id.in_(uids)))
        db.execute(delete(AuditLog).where(AuditLog.actor_user_id.in_(uids)))
        for u in users:
            db.delete(u)
        db.commit()


def test_expired_requirement_hidden_from_search_and_rejects_late_applications() -> None:
    client = TestClient(app)
    e_org, _, h_org, _, _ = _reg_login(client, "INSTITUTION", "Deadline Org")
    e_exp, _, h_exp, _, _ = _reg_login(client, "EXPERT", "Deadline Expert")
    emails = [e_org, e_exp]
    try:
        org = client.post(
            "/api/v1/organizations",
            headers=h_org,
            json={
                "org_kind": "INSTITUTION",
                "org_type": "College",
                "name": f"Deadline College {uuid.uuid4().hex[:6]}",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
            },
        ).json()
        with get_session_factory()() as db:
            db.add(
                VerificationClaim(
                    organization_id=uuid.UUID(org["id"]),
                    claim_type=VerificationClaimType.INSTITUTION.value,
                    status=VerificationStatus.VERIFIED.value,
                )
            )
            db.commit()
        client.post(
            "/api/v1/experts/profile",
            headers=h_exp,
            json={
                "headline": "Systems Trainer",
                "qualification": "PhD",
                "city": "Indore",
                "state": "Madhya Pradesh",
            },
        )
        cat_id = client.get("/api/v1/categories").json()[0]["id"]
        yesterday_ist = (datetime.now(IST).date() - timedelta(days=1)).isoformat()
        today_ist = datetime.now(IST).date().isoformat()
        tag = uuid.uuid4().hex[:6]

        expired_req = client.post(
            "/api/v1/requirements",
            headers=h_org,
            json={
                "organization_id": org["id"],
                "category_id": cat_id,
                "title": f"ExpiredReq{tag}",
                "subject": "Systems",
                "description": "Deadline has already passed yesterday IST.",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
                "application_deadline": yesterday_ist,
                "status": "PUBLISHED",
            },
        ).json()
        open_req = client.post(
            "/api/v1/requirements",
            headers=h_org,
            json={
                "organization_id": org["id"],
                "category_id": cat_id,
                "title": f"OpenTodayReq{tag}",
                "subject": "Systems",
                "description": "Deadline is today IST so still open.",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
                "application_deadline": today_ist,
                "status": "PUBLISHED",
            },
        ).json()

        # Expired hidden from public search; open-today visible
        assert client.get(f"/api/v1/requirements?q=ExpiredReq{tag}").json()["total"] == 0
        assert client.get(f"/api/v1/requirements?q=OpenTodayReq{tag}").json()["total"] == 1

        # Late application rejected with 409; today IST allowed (201)
        late = client.post(
            f"/api/v1/requirements/{expired_req['id']}/applications",
            headers=h_exp,
            json={"proposal": "Submitting after deadline should be refused."},
        )
        assert late.status_code == 409, f"Expected 409, got {late.status_code}: {late.text}"
        on_time = client.post(
            f"/api/v1/requirements/{open_req['id']}/applications",
            headers=h_exp,
            json={"proposal": "Submitting on deadline day IST should succeed."},
        )
        assert on_time.status_code == 201
    finally:
        _cleanup(emails)


def test_admin_cannot_reactivate_account_with_pending_deletion() -> None:
    client = TestClient(app)
    e_admin, _, h_admin, _, _ = _reg_login(client, "EXPERT", "Reactivate Admin", make_admin=True)
    e_user, id_user, h_user, _, _ = _reg_login(client, "EXPERT", "Deleting User")
    emails = [e_admin, e_user]
    try:
        del_req = client.post(
            "/api/v1/auth/me/deletion-request",
            headers=h_user,
            json={"current_password": "StrongPassword123", "confirm_deletion": True},
        )
        assert del_req.status_code == 200, del_req.text

        react = client.patch(
            f"/api/v1/admin/users/{id_user}/status",
            headers=h_admin,
            json={"action": "ACTIVATE", "reason": "Try reactivating deleted account"},
        )
        assert react.status_code == 409, f"Expected 409, got {react.status_code}: {react.text}"
        with get_session_factory()() as db:
            u = db.get(User, id_user)
            assert u.is_active is False
    finally:
        _cleanup(emails)


def test_concurrent_refresh_grace_window_and_delayed_reuse_revocation() -> None:
    client = TestClient(app)
    e_user, _, _, csrf, raw_refresh = _reg_login(client, "EXPERT", "Refresh Race User")
    emails = [e_user]
    try:
        def do_refresh() -> tuple[int, str | None]:
            c = TestClient(app)
            c.cookies.set("ac_csrf_token", csrf)
            c.cookies.set("ac_refresh_token", raw_refresh, path="/api/v1/auth")
            r = c.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:5173", "X-CSRF-Token": csrf},
            )
            return r.status_code, r.cookies.get("ac_refresh_token")

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: do_refresh(), range(2)))

        codes = sorted(code for code, _ in results)
        assert codes == [200, 409], f"Expected [200, 409], got {codes}"

        # Winner's new refresh token MUST remain valid (session survived the 10s grace race!)
        winner_refresh = next(tok for code, tok in results if code == 200 and tok)
        c_ok = TestClient(app)
        c_ok.cookies.set("ac_csrf_token", csrf)
        c_ok.cookies.set("ac_refresh_token", winner_refresh, path="/api/v1/auth")
        ok_resp = c_ok.post(
            "/api/v1/auth/refresh",
            headers={"Origin": "http://localhost:5173", "X-CSRF-Token": csrf},
        )
        assert ok_resp.status_code == 200, f"Winner session should survive race, got {ok_resp.status_code}"
        latest_refresh = ok_resp.cookies.get("ac_refresh_token")

        # Replaying the original token AFTER >10s MUST revoke the entire family!
        with get_session_factory()() as db:
            old_row = db.scalar(
                select(AuthToken).where(
                    AuthToken.token_hash == hash_token(raw_refresh),
                    AuthToken.token_type == TokenType.REFRESH.value,
                )
            )
            assert old_row is not None
            old_row.consumed_at = datetime.now(timezone.utc) - timedelta(seconds=30)
            db.commit()

        c_replay = TestClient(app)
        c_replay.cookies.set("ac_csrf_token", csrf)
        c_replay.cookies.set("ac_refresh_token", raw_refresh, path="/api/v1/auth")
        replay_resp = c_replay.post(
            "/api/v1/auth/refresh",
            headers={"Origin": "http://localhost:5173", "X-CSRF-Token": csrf},
        )
        assert replay_resp.status_code == 401

        # Latest token in the family must now be revoked too
        c_after = TestClient(app)
        c_after.cookies.set("ac_csrf_token", csrf)
        c_after.cookies.set("ac_refresh_token", latest_refresh, path="/api/v1/auth")
        assert (
            c_after.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:5173", "X-CSRF-Token": csrf},
            ).status_code
            == 401
        )
    finally:
        _cleanup(emails)
