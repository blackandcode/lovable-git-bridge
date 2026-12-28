"""Lovable Git Bridge: delivers reviewed Lovable drafts to a production repository, and brings production back."""

VERSION = "0.1.0"


class BridgeError(Exception):
    """Something the person has to know about. The text says what happened and what to do next."""


class Undecided(BridgeError):
    """Work stopped at a place where a person, or Claude, has to decide. Nothing is lost."""
