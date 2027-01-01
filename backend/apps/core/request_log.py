"""Keep paths, query strings and exception messages out of Django request logs."""
import logging
from pathlib import Path
import traceback


class RequestSummary(logging.Filter):
    def filter(self, record):
        status = getattr(record, "status_code", None)
        kind = record.exc_info[0].__name__ if record.exc_info and record.exc_info[0] else "HTTP"
        request = getattr(record, "request", None)
        request_id = getattr(request, "whc_request_id", "unavailable")
        frames = []
        if record.exc_info and record.exc_info[2]:
            frames = [f"{Path(frame.filename).name}:{frame.lineno}:{frame.name}"
                      for frame in traceback.extract_tb(record.exc_info[2])[-8:]]
        # Preserve useful stack locations without recording exception text, request paths, query strings,
        # or runtime values that may contain member data or single-use tokens.
        record.msg = "%s request error (status %s, request_id=%s, frames=%s)"
        record.args = (kind, status if isinstance(status, int) else "unknown", request_id,
                       " <- ".join(frames) or "unavailable")
        record.exc_info = record.exc_text = record.stack_info = None
        return True
