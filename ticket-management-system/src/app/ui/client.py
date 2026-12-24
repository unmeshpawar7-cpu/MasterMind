"""The UI's way to talk to the tickets API. No Streamlit here, so it is easy to test.

The UI is just another client of the API: it logs in, sends the token with every call, and turns the
API's error shape ({"error": {"code", "message", "details"}}) into a sentence a person can act on.
"""
import os

import httpx
import jwt

DEFAULT_URL = "http://127.0.0.1:8000"
PREFIX = "/api/v1/tickets"


class UiError(Exception):
    """Something the person using the UI should read. signed_out: the API no longer accepts the token."""

    def __init__(self, message: str, *, signed_out: bool = False):
        super().__init__(message)
        self.signed_out = signed_out


def friendly_error(response: httpx.Response) -> str:
    """One sentence for a person, from the API's error shape."""
    try:
        body = response.json().get("error")
    except ValueError:
        body = None
    if not isinstance(body, dict):
        return f"Unexpected answer from the API ({response.status_code})"
    if body.get("code") == "validation_error":
        return "; ".join(f"{d['field'].split('.')[-1]}: {d['problem']}" for d in body.get("details") or [])
    if body.get("code") == "forbidden":
        return "Your role can't do this. Ask a clerk."
    return body.get("message", f"Error {response.status_code}")


def role_from_token(token: str) -> str:
    """Read the role from the token to decide what to SHOW. The API still decides what is ALLOWED."""
    return jwt.decode(token, options={"verify_signature": False}).get("role", "viewer")


class ApiClient:
    def __init__(self, token: str | None = None, base_url: str | None = None):
        self.base_url = base_url or os.environ.get("API_BASE_URL", DEFAULT_URL)
        self.token = token
        self.http = httpx.Client(base_url=self.base_url, timeout=5.0)

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    def _send(self, method: str, path: str, **options) -> httpx.Response:
        """One request; a UiError instead of a technical one when the API does not answer."""
        try:
            return self.http.request(method, path, **options)
        except httpx.TransportError as err:
            raise UiError("The ticket API is not answering. Check that it is running, then try again.") from err

    def _check(self, response: httpx.Response) -> dict:
        """The JSON body of a success; a UiError with a friendly sentence otherwise."""
        if response.is_success:
            return response.json()
        raise UiError(friendly_error(response), signed_out=response.status_code == 401)

    def login(self, username: str, password: str) -> str:
        """Log in and keep the token; UiError if the API says no."""
        response = self._send("POST", "/token", data={"username": username, "password": password})
        self.token = self._check(response)["access_token"]
        return self.token

    def list_page(self, status: str | None = None, limit: int = 10, offset: int = 0) -> dict:
        """One page: {"items", "total", "limit", "offset", "next_offset"}."""
        params = {"limit": limit, "offset": offset}
        if status is not None:
            params["status"] = status
        return self._check(self._send("GET", PREFIX, params=params, headers=self._headers()))

    def get(self, key: str) -> dict:
        return self._check(self._send("GET", f"{PREFIX}/{key}", headers=self._headers()))

    def create(self, record: dict) -> dict:
        return self._check(self._send("POST", PREFIX, json=record, headers=self._headers()))

    def update(self, key: str, changes: dict) -> dict:
        return self._check(self._send("PATCH", f"{PREFIX}/{key}", json=changes, headers=self._headers()))
