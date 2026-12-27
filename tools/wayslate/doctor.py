"""CLI registration for doctor."""
if __package__ == "wayslate":
    from context_doctor import configure, diagnose_home, run  # noqa: F401
else:
    from ..context_doctor import configure, diagnose_home, run  # noqa: F401


def register(commands):
    configure(commands.add_parser("doctor", help="diagnose context without repair"))
