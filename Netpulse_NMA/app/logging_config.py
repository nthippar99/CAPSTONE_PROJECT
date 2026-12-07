import logging

import structlog

_configured = False
_HANDLER_MARKER = "_netpulse_structlog_handler"
_SENSITIVE_FIELD_NAMES = frozenset(
    {"password", "hashed_password", "token", "access_token",
     "api_key", "authorization", "secret", "jwt_secret_key"}
)


def _remove_exception_info(logger, method_name, event_dict):
    event_dict.pop("exc_info", None)
    return event_dict


def _redact_sensitive_fields(logger, method_name, event_dict):
    for field_name in event_dict:
        if isinstance(field_name, str) and field_name.lower() in _SENSITIVE_FIELD_NAMES:
            event_dict[field_name] = "***"
    return event_dict


def configure_logging() -> None:
    global _configured
    if _configured:
        return

    timestamp = structlog.processors.TimeStamper(fmt="iso", key="timestamp")
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            timestamp,
            _remove_exception_info,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    app_logger = logging.getLogger("app")
    app_logger.setLevel(logging.INFO)
    app_logger.propagate = False

    handler = next(
        (
            existing
            for existing in app_logger.handlers
            if getattr(existing, _HANDLER_MARKER, False)
        ),
        None,
    )
    if handler is None:
        handler = logging.StreamHandler()
        setattr(handler, _HANDLER_MARKER, True)
        app_logger.addHandler(handler)

    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=[
                structlog.contextvars.merge_contextvars,
                structlog.processors.add_log_level,
                timestamp,
            ],
            processors=[
                _remove_exception_info,
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                _redact_sensitive_fields,
                structlog.processors.JSONRenderer(),
            ],
        )
    )
    _configured = True