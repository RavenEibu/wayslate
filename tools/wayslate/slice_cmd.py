"""CLI registration for deterministic capsule slicing (`wayslate slice`)."""
if __package__ == "wayslate":
    from context_slice import configure, evaluate, show
else:
    from ..context_slice import configure, evaluate, show


def register(commands):
    configure(commands.add_parser("slice", help="outline or extract exact literal sections from long capsules"))
