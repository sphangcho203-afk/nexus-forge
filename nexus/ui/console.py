from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown
from rich.syntax import Syntax
from nexus.ui.logo import LOGO, ASCII_LOGO

class NexusConsole:
    def __init__(self, *, plain: bool = False, no_animation: bool = False) -> None:
        self.plain = plain
        self.no_animation = no_animation
        self.console = Console(no_color=plain)

    def banner(self, version: str, provider: str, model: str, cwd: str) -> None:
        logo = ASCII_LOGO if self.plain else LOGO
        body = f"{logo}\n\nVersion {version}  •  {provider}:{model}\nWorkspace {cwd}"
        self.console.print(body if self.plain else Panel(body, border_style="cyan"))

    def info(self, message: str) -> None: self.console.print(f"[cyan]i[/cyan] {message}" if not self.plain else f"i {message}")
    def success(self, message: str) -> None: self.console.print(f"[green]●[/green] {message}" if not self.plain else f"OK {message}")
    def warning(self, message: str) -> None: self.console.print(f"[yellow]![/yellow] {message}" if not self.plain else f"WARN {message}")
    def error(self, message: str) -> None: self.console.print(f"[red]×[/red] {message}" if not self.plain else f"ERROR {message}")
    def markdown(self, text: str) -> None: self.console.print(text if self.plain else Markdown(text))
    def json(self, text: str) -> None: self.console.print(Syntax(text, "json", word_wrap=True) if not self.plain else text)
    def diff(self, text: str) -> None: self.console.print(Syntax(text, "diff", word_wrap=True) if not self.plain else text)
