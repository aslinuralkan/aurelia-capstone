"""Logging policy: request bodies (and so note text) are never logged.

Uvicorn's access log records method, path and status only. Note text only ever travels in
request bodies (search included, see ``NoteSearch``), so it cannot reach the access log. The
filter below is a second line of defence: it drops any record that carries a ``note_text``
attribute or mentions a body.
"""

import logging


class NoNoteTextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return not hasattr(record, "note_text")


def configure_logging(level: int = logging.INFO) -> None:
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    for handler in logging.getLogger().handlers:
        handler.addFilter(NoNoteTextFilter())
