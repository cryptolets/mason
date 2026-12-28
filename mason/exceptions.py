"""
Mason exceptions.
"""


class LoginError(ValueError):
    """
    The agent cannot start with the current login.
    """


class DispatchError(ValueError):
    """
    Mason could not start the parallel step or all its workers failed.
    """
