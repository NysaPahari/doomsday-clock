"""Safety safeguards: secret scrubbing and append-only audit logging."""

from expiry.safety.scrubber import scrub_secrets

__all__ = ["scrub_secrets"]
