import io
import json
import logging

import structlog

from app.logging_config import configure_logging


def test_structlog_redacts_sensitive_fields_in_json_output():
    configure_logging()
    app_logger = logging.getLogger("app")
    handler = app_logger.handlers[0]
    original_stream = handler.stream
    output = io.StringIO()
    handler.setStream(output)
    try:
        structlog.get_logger("app.redaction_test").info(
            "redaction_demo",
            token="DEMO-DO-NOT-USE",
            Token="DEMO-DO-NOT-USE",
            password="DEMO-DO-NOT-USE",
            API_KEY="DEMO-DO-NOT-USE",
            authorization="DEMO-DO-NOT-USE",
            secret="DEMO-DO-NOT-USE",
            device_id="RTR-TEST",
            token_hint="not-sensitive",
        )
    finally:
        handler.setStream(original_stream)

    event = json.loads(output.getvalue())
    assert event["token"] == "***"
    assert event["Token"] == "***"
    assert event["password"] == "***"
    assert event["API_KEY"] == "***"
    assert event["authorization"] == "***"
    assert event["secret"] == "***"
    assert event["device_id"] == "RTR-TEST"
    assert event["token_hint"] == "not-sensitive"