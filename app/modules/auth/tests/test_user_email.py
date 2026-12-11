"""#353: user responses carry the email the login signs in with."""
from app.modules.auth.constants import login_email
from app.modules.auth.models.auth_models import User
from app.modules.auth.schemas.auth_schemas import UserAdminDTO, UserPublic


def test_login_email_rule():
    assert login_email("mona@example.com") == "mona@example.com"
    assert login_email("mona") == "mona@system.local"


def test_user_shapes_include_email():
    for username, email in (("mona@example.com", "mona@example.com"), ("mona", "mona@system.local")):
        user = User(id=7, username=username, role="admin")
        assert UserPublic.model_validate(user).model_dump()["email"] == email
        assert UserAdminDTO.model_validate(user).model_dump()["email"] == email


def test_auth_me_returns_email(client, override_auth, mock_admin_headers):
    r = client.get("/api/v1/auth/me", headers=mock_admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["email"] == login_email(body["username"])


def test_admin_users_list_returns_email(client, override_auth, mock_admin_headers):
    r = client.get("/api/v1/admin/users", headers=mock_admin_headers)
    assert r.status_code == 200
    rows = r.json()["data"]
    assert rows and all(row["email"] == login_email(row["username"]) for row in rows)
