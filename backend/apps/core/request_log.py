"""Keep paths, query strings and exception messages out of Django request logs."""
import logging


class RequestSummary(logging.Filter):
    def filter(self, record):
        status = getattr(record, "status_code", None)
        kind = record.exc_info[0].__name__ if record.exc_info and record.exc_info[0] else "HTTP"
        record.msg = "%s request error (status %s)"
        record.args = (kind, status if isinstance(status, int) else "unknown")
        record.exc_info = record.exc_text = record.stack_info = None
        return True
