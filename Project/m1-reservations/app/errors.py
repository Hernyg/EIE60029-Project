class Error(Exception):
    """Application error rendered as {"error": {"code", "message", "details"}}."""

    def __init__(self, status, code, message, details=None):
        super().__init__(message)
        self.status, self.code, self.message, self.details = status, code, message, details
