"""Log redaction: keep provider secrets out of log records.

The Geoapify key travels as an `apiKey` query param and httpx logs
full request URLs at INFO level — without redaction the key lands in
every log file. The filter attaches once to the `httpx` logger and
rewrites the formatted message before emission.
"""

import logging

from app.core.settings import LOG_SECRET_PARAM_RE, LOG_SECRET_PATH_RE


class SecretRedactionFilter(logging.Filter):
    """Mask credential query params inside a log record's message."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Rewrite the rendered message in place; never drops records.

        Args:
            record: Log record being emitted.

        Returns:
            True — the record is always kept, only masked.
        """
        rendered = record.getMessage()
        masked = LOG_SECRET_PARAM_RE.sub(r"\1=***", rendered)
        masked = LOG_SECRET_PATH_RE.sub("/bot***", masked)
        if masked != rendered:
            record.msg = masked
            record.args = ()
        return True


def install_secret_redaction() -> None:
    """Attach the redaction filter to the httpx logger once.

    Idempotent: Container construction happens per process (API,
    celery worker, ad-hoc scripts) and tests — the marker prevents
    stacking filters on repeated calls.
    """
    http_logger = logging.getLogger("httpx")
    if not any(
        isinstance(f, SecretRedactionFilter) for f in http_logger.filters
    ):
        http_logger.addFilter(SecretRedactionFilter())
