"""Exception types raised at the package's boundaries."""


class AgentAdoptionError(Exception):
    """Base class for all errors raised by this package."""


class InvalidUrlError(AgentAdoptionError, ValueError):
    """The URL given by a user cannot be analyzed (bad scheme, no host, private host...)."""
