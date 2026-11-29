"""Per-team Drive client/token file isolation tests (no network, no real values).

Every credential string here is a throwaway test placeholder. The token root is
pointed at pytest's tmp_path for each test, so nothing is written to a real
server token directory.
"""

import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app import drive_oauth as oauth  # noqa: E402
from app.schemas import TeamIn  # noqa: E402
from app.services import create_team as package_create_team  # noqa: E402
from app.services import teams as teams_module  # noqa: E402

TEAM_A = "team-a"
TEAM_B = "team-b"
CLIENT_A = "team-a-oauth-client"
SECRET_A = "team-a-oauth-secret"
CLIENT_B = "team-b-oauth-client"
SECRET_B = "team-b-oauth-secret"
REDIRECT = "https://app.example/api/drive/oauth/callback"
REFRESH = "team-a-refresh-token"


@pytest.fixture
def token_root(tmp_path, monkeypatch):
    root = tmp_path / ".tokens"
    monkeypatch.setenv("QB_DRIVE_TOKEN_DIR", str(root))
    return root


def test_set_team_client_writes_private_atomic_file(token_root, monkeypatch):
    chmod_calls = []
    real_chmod = oauth.os.chmod

    def record_chmod(path, mode):
        chmod_calls.append((Path(path).name, mode))
        return real_chmod(path, mode)

    monkeypatch.setattr(oauth.os, "chmod", record_chmod)
    oauth.set_team_client(TEAM_A, CLIENT_A, SECRET_A, REDIRECT)

    path = token_root / "teams" / TEAM_A / "oauth_client.json"
    assert path.is_file()
    assert oauth.team_client(TEAM_A) == {
        "client_id": CLIENT_A,
        "client_secret": SECRET_A,
        "redirect_uri": REDIRECT,
    }
    assert chmod_calls and all(mode == 0o600 for _, mode in chmod_calls)
    assert sorted(p.name for p in path.parent.iterdir()) == ["oauth_client.json"]


def test_team_client_and_token_are_isolated_per_team(token_root):
    oauth.set_team_client(TEAM_A, CLIENT_A, SECRET_A, REDIRECT)
    oauth.set_team_client(TEAM_B, CLIENT_B, SECRET_B, REDIRECT)
    oauth.save_team_token(TEAM_A, {"refresh_token": REFRESH, "email": "a@example.com"})

    assert oauth.team_client(TEAM_A)["client_id"] == CLIENT_A
    assert oauth.team_client(TEAM_B)["client_id"] == CLIENT_B
    assert oauth.team_client(TEAM_A)["client_secret"] == SECRET_A
    assert oauth.team_client(TEAM_B)["client_secret"] == SECRET_B
    assert oauth.team_token_exists(TEAM_A) is True
    assert oauth.team_token_exists(TEAM_B) is False
    assert (token_root / "teams" / TEAM_A / "token.json").is_file()
    assert not (token_root / "teams" / TEAM_B / "token.json").exists()


def test_package_service_create_team_writes_client_file(client, tmp_path, monkeypatch):
    """The legacy services.create_team import uses the same Drive wiring."""
    root = tmp_path / "package-service-tokens"
    monkeypatch.setenv("QB_DRIVE_TOKEN_DIR", str(root))
    team = package_create_team(
        client,
        "owner-1",
        TeamIn(
            name="Package team",
            drive_client_id=CLIENT_A,
            drive_client_secret=SECRET_A,
        ),
    )
    client_file = root / "teams" / team.team_id / "oauth_client.json"
    assert client_file.is_file()
    assert oauth.team_client(team.team_id) == {
        "client_id": CLIENT_A,
        "client_secret": SECRET_A,
        "redirect_uri": "",
    }


def test_create_team_removes_row_when_client_write_fails(client, tmp_path, monkeypatch):
    """A failed client write must not leave a team row behind."""
    root = tmp_path / "failed-tokens"
    monkeypatch.setenv("QB_DRIVE_TOKEN_DIR", str(root))

    def fail(*args, **kwargs):
        raise oauth.OAuthError("client write failed")

    monkeypatch.setattr(teams_module, "set_team_client", fail)
    with pytest.raises(oauth.OAuthError):
        teams_module.create_team(
            client,
            "owner-2",
            TeamIn(
                name="Doomed team",
                drive_client_id=CLIENT_A,
                drive_client_secret=SECRET_A,
            ),
        )
    assert client.table("teams").select().execute()["data"] == []
    assert not root.exists() or list(root.rglob("*")) == []


@pytest.mark.parametrize("team_id", ["../outside", "a/b", "..", ".", "a\\b", "/absolute", ""])
def test_team_id_path_traversal_is_rejected(token_root, team_id):
    for call in (
        lambda: oauth.set_team_client(team_id, CLIENT_A, SECRET_A, REDIRECT),
        lambda: oauth.team_client(team_id),
        lambda: oauth.team_token_exists(team_id),
        lambda: oauth.save_team_token(team_id, {"refresh_token": REFRESH}),
        lambda: oauth.read_team_token(team_id),
    ):
        with pytest.raises(oauth.OAuthError):
            call()
    assert list(token_root.rglob("*")) == []


def test_no_global_client_fallback(token_root, monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "host-sign-in-client")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "host-sign-in-only-secret")
    assert oauth.team_client(TEAM_A) is None
    with pytest.raises(oauth.OAuthError):
        oauth.team_authorize_url(TEAM_A, "signed-state")
    with pytest.raises(oauth.OAuthError):
        oauth.exchange_team_code(TEAM_A, "one-time-code", REDIRECT)

    oauth.set_team_client(TEAM_A, CLIENT_A, SECRET_A, REDIRECT)
    url = oauth.team_authorize_url(TEAM_A, "signed-state")
    assert f"client_id={CLIENT_A}" in url
    assert "host-sign-in-client" not in url
    assert "host-sign-in-only-secret" not in url


def test_save_team_token_is_atomic_and_readable(token_root, monkeypatch):
    chmod_calls = []
    real_chmod = oauth.os.chmod

    def record_chmod(path, mode):
        chmod_calls.append((Path(path).name, mode))
        return real_chmod(path, mode)

    monkeypatch.setattr(oauth.os, "chmod", record_chmod)
    payload = {
        "refresh_token": REFRESH,
        "access_token": "short-lived-access-token",
        "scope": "https://www.googleapis.com/auth/drive",
        "email": "owner@example.com",
    }
    oauth.save_team_token(TEAM_A, payload)
    assert oauth.read_team_token(TEAM_A) == payload
    assert chmod_calls and all(mode == 0o600 for _, mode in chmod_calls)
    assert sorted(p.name for p in (token_root / "teams" / TEAM_A).iterdir()) == [
        "token.json"
    ]


def test_connected_drive_reads_folder_from_db_and_credentials_from_files(token_root, client):
    oauth.set_team_client(TEAM_A, CLIENT_A, SECRET_A, REDIRECT)
    oauth.save_team_token(TEAM_A, {"refresh_token": REFRESH, "email": "owner@example.com"})
    client.table("teams").insert(
        {"id": TEAM_A, "drive_folder_id": "private-folder", "drive_status": "connected"}
    ).execute()

    connection = oauth.connected_drive(client, None, TEAM_A)
    assert set(connection) == {
        "refresh_token",
        "folder_id",
        "client_id",
        "client_secret",
        "email",
    }
    assert connection["refresh_token"] == REFRESH
    assert connection["folder_id"] == "private-folder"
    assert connection["client_id"] == CLIENT_A
    assert connection["client_secret"] == SECRET_A
    assert connection["email"] == "owner@example.com"

    client.table("teams").update({"drive_folder_id": ""}).eq("id", TEAM_A).execute()
    assert oauth.connected_drive(client, None, TEAM_A) is None
    client.table("teams").update({"drive_folder_id": "private-folder"}).eq("id", TEAM_A).execute()
    os.remove(token_root / "teams" / TEAM_A / "token.json")
    assert oauth.connected_drive(client, None, TEAM_A) is None
