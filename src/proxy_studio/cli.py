import typer


app = typer.Typer(
    name="proxy-studio",
    help="Surfshark Proxy Studio manager.",
    add_completion=False,
)


@app.callback(invoke_without_command=True)
def main() -> None:
    """Surfshark Proxy Studio manager."""
