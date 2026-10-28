"""Everything the API touches, injected, so tests run it on fixture data and a fixed clock."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session, sessionmaker

from calscan.adapters.schwab import REFRESH_TOKEN_DAYS, token_age_days
from calscan.api.models import Credentials
from calscan.events import EventsCalendar, load_events
from calscan.jobs.snapshot import Sources, alert_sender, live_sources
from calscan.settings import AppConfig, Settings
from calscan.store.db import get_engine, get_session_factory


@dataclass(frozen=True)
class ApiDeps:
    session_factory: sessionmaker[Session]
    cfg: AppConfig
    events: EventsCalendar
    sources: Callable[[], Sources]
    notify: Callable[[list[str]], str]
    credentials: Callable[[], Credentials]
    clock: Callable[[], datetime]  # aware UTC


def build_deps(
    settings: Settings, session_factory: sessionmaker[Session] | None = None
) -> ApiDeps:
    secrets = settings.secrets

    def credentials() -> Credentials:
        return Credentials(
            schwab_token_age_days=token_age_days(secrets),
            schwab_token_lifetime_days=REFRESH_TOKEN_DAYS,
            alpaca_keys_present=bool(secrets.alpaca_api_key and secrets.alpaca_secret_key),
        )

    return ApiDeps(
        session_factory=session_factory or get_session_factory(get_engine()),
        cfg=settings.config,
        events=load_events(),
        sources=lambda: live_sources(settings),  # lazy: building deps never touches a broker
        notify=alert_sender(settings.config, secrets),
        credentials=credentials,
        clock=lambda: datetime.now(UTC),
    )
