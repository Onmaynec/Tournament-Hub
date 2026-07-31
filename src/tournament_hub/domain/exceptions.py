class TournamentHubError(Exception):
    """Base business exception."""


class TournamentNotFound(TournamentHubError):
    pass


class MatchNotFound(TournamentHubError):
    pass


class PermissionDenied(TournamentHubError):
    pass


class InvalidTournamentState(TournamentHubError):
    pass


class RegistrationClosed(TournamentHubError):
    pass


class AlreadyRegistered(TournamentHubError):
    pass


class MatchAlreadyCompleted(TournamentHubError):
    pass


class ResultConflict(TournamentHubError):
    pass


class DisputeAlreadyOpen(TournamentHubError):
    pass
