
from google_auth_oauthlib.flow import InstalledAppFlow
import json

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload"
]

flow = InstalledAppFlow.from_client_secrets_file(
    "credentials.json",
    SCOPES
)

credentials = flow.run_local_server(
    port=8080,
    access_type="offline",
    prompt="consent"
)

print("CLIENT ID:", credentials.client_id)
print("CLIENT SECRET:", credentials.client_secret)
print("REFRESH TOKEN:", credentials.refresh_token)
