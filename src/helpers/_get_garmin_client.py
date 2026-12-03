import os
import time
from dataclasses import dataclass

from dotenv import load_dotenv
from garminconnect import (
    Garmin,
    GarminConnectAuthenticationError,
    GarminConnectConnectionError,
)

# Garmin renvoie parfois une erreur 401 ou une coupure passagère : on réessaie
# quelques fois avant de considérer que le jeton est vraiment refusé.
LOGIN_ATTEMPTS = 3
LOGIN_RETRY_DELAYS = (5, 15)


@dataclass(frozen=True)
class GarminConfiguration:
    activity_fetch_limit: int


def get_garmin_client() -> tuple[Garmin, GarminConfiguration]:
    load_dotenv()

    print("Initializing Garmin client...")

    garmin_client = _get_garmin_client()
    garmin_configuration = _get_garmin_configuration()

    print("Garmin client authenticated successfully.")

    return garmin_client, garmin_configuration


def _get_garmin_client() -> Garmin:
    garmin_auth_token = os.getenv("GARMIN_AUTH_TOKEN")

    if not garmin_auth_token:
        raise ValueError(
            "GARMIN_AUTH_TOKEN is required. "
            "See README_AUTH_SETUP.md for instructions on generating a token."
        )

    # GARMIN_AUTH_TOKEN is passed as an inline JSON string (>512 chars), so the
    # library treats it as token data rather than a file path. This means the
    # access token is refreshed in memory on each run via diauth.garmin.com
    # (standard OAuth2 refresh — separate from the SSO endpoints that are
    # rate-limited), but the refreshed token is never written back anywhere.
    #
    # This is safe as long as Garmin issues non-rotating refresh tokens, which
    # is currently the case. If that ever changes and runs start failing with
    # 401s, we might need to add a workflow step that writes the updated token
    # back to the GARMIN_AUTH_TOKEN secret after each run via `gh secret set`,
    # or otherwise persist the token across runs.
    last_error: Exception | None = None
    for attempt in range(1, LOGIN_ATTEMPTS + 1):
        garmin_client = Garmin()
        try:
            garmin_client.login(tokenstore=garmin_auth_token)
            return garmin_client
        except (GarminConnectAuthenticationError, GarminConnectConnectionError) as error:
            last_error = error
            if attempt < LOGIN_ATTEMPTS:
                delay = LOGIN_RETRY_DELAYS[min(attempt - 1, len(LOGIN_RETRY_DELAYS) - 1)]
                print(
                    f"Connexion Garmin refusée (tentative {attempt}/{LOGIN_ATTEMPTS}) : "
                    f"{error}. Nouvelle tentative dans {delay} s…"
                )
                time.sleep(delay)

    message = (
        f"Garmin a refusé le jeton GARMIN_AUTH_TOKEN après {LOGIN_ATTEMPTS} tentatives ({last_error}). "
        "Le jeton a probablement expiré ou a été révoqué (changement de mot de passe Garmin, "
        "accès révoqué…). Génère un nouveau jeton en suivant README_AUTH_SETUP.md, "
        "puis remplace le secret GARMIN_AUTH_TOKEN dans GitHub "
        "(Settings → Secrets and variables → Actions)."
    )
    # Ligne d'annotation GitHub : elle apparaît en rouge en haut de l'exécution.
    print(f"::error title=Jeton Garmin refusé::{message}")
    raise RuntimeError(message) from last_error


def _get_garmin_configuration():
    return GarminConfiguration(
        activity_fetch_limit=int(os.getenv("GARMIN_ACTIVITIES_FETCH_LIMIT", "10")),
    )
