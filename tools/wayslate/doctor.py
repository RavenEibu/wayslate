"""CLI registration for doctor."""
if __package__ == "wayslate":
    from context_doctor import configure, run
else:
    from ..context_doctor import configure, run


def register(commands):
    configure(commands.add_parser("doctor", help="diagnose context without repair"))
