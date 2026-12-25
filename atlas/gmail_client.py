"""Read-only access to Gmail."""
import json
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from atlas.crypto import TokenStore

# READ-ONLY. Atlas can never send, delete or change your emails with this permission.
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


def get_credentials(store: TokenStore, credentials_file: str) -> Credentials:
    """Use the saved token, refresh it if expired, or open the browser to sign in."""
    token_json = store.load()
    creds = Credentials.from_authorized_user_info(json.loads(token_json), SCOPES) if token_json else None

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    else:
        if not Path(credentials_file).exists():
            raise FileNotFoundError(
                f"{credentials_file} not found. Download your OAuth client (Desktop app) "
                "from Google Cloud and save it with that name in the project folder."
            )
        flow = InstalledAppFlow.from_client_secrets_file(credentials_file, SCOPES)
        creds = flow.run_local_server(port=0)

    store.save(creds.to_json())
    return creds


class GmailClient:
    def __init__(self, creds: Credentials):
        self._service = build("gmail", "v1", credentials=creds, cache_discovery=False)

    def list_message_ids(self, days: int) -> list[str]:
        ids: list[str] = []
        page_token = None
        while True:
            resp = (
                self._service.users()
                .messages()
                .list(userId="me", q=f"newer_than:{days}d", maxResults=100, pageToken=page_token)
                .execute()
            )
            ids.extend(m["id"] for m in resp.get("messages", []))
            page_token = resp.get("nextPageToken")
            if not page_token:
                return ids

    def get_message(self, message_id: str) -> dict:
        return self._service.users().messages().get(userId="me", id=message_id, format="full").execute()