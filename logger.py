"""
Structured logging utility for VideoRAG application.
Provides JSON-formatted logs with correlation IDs and PII redaction.
"""
import logging
import json
import sys
from datetime import datetime
from typing import Any, Dict, Optional
from contextvars import ContextVar
import re


# Context variable for correlation ID
correlation_id: ContextVar[Optional[str]] = ContextVar('correlation_id', default=None)


class StructuredLogger:
    """Structured JSON logger with PII redaction"""
    
    PII_PATTERNS = [
        (r'\b\d{3}-\d{2}-\d{4}\b', '[SSN]'),  # SSN
        (r'\b\d{16}\b', '[CARD]'),  # Credit card
        (r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', '[EMAIL]'),  # Email
    ]
    
    def __init__(self, name: str, level: str = "INFO"):
        self.logger = logging.getLogger(name)
        self.logger.setLevel(getattr(logging, level))
        
        if not self.logger.handlers:
            handler = logging.StreamHandler(sys.stdout)
            handler.setFormatter(self._get_formatter())
            self.logger.addHandler(handler)
    
    def _get_formatter(self) -> logging.Formatter:
        """Get JSON formatter"""
        return logging.Formatter(
            '%(message)s',
            datefmt='%Y-%m-%dT%H:%M:%S'
        )
    
    def _redact_pii(self, message: str) -> str:
        """Redact PII from log messages"""
        for pattern, replacement in self.PII_PATTERNS:
            message = re.sub(pattern, replacement, message)
        return message
    
    def _format_log(
        self,
        level: str,
        message: str,
        extra: Optional[Dict[str, Any]] = None
    ) -> str:
        """Format log entry as JSON"""
        log_entry = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "severity": level,
            "message": self._redact_pii(message),
            "correlation_id": correlation_id.get(),
        }
        
        if extra:
            log_entry.update(extra)
        
        return json.dumps(log_entry)
    
    def debug(self, message: str, **kwargs):
        """Log debug message"""
        self.logger.debug(self._format_log("DEBUG", message, kwargs))
    
    def info(self, message: str, **kwargs):
        """Log info message"""
        self.logger.info(self._format_log("INFO", message, kwargs))
    
    def warning(self, message: str, **kwargs):
        """Log warning message"""
        self.logger.warning(self._format_log("WARNING", message, kwargs))
    
    def error(self, message: str, **kwargs):
        """Log error message"""
        self.logger.error(self._format_log("ERROR", message, kwargs))
    
    def critical(self, message: str, **kwargs):
        """Log critical message"""
        self.logger.critical(self._format_log("CRITICAL", message, kwargs))


def get_logger(name: str) -> StructuredLogger:
    """Get a structured logger instance"""
    return StructuredLogger(name)


def set_correlation_id(request_id: str) -> None:
    """Set correlation ID for request tracing"""
    correlation_id.set(request_id)


def get_correlation_id() -> Optional[str]:
    """Get current correlation ID"""
    return correlation_id.get()
