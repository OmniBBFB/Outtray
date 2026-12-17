"""Add a scoped Kitty hyperlink rule without replacing user actions."""

from pathlib import Path

from install import BIN, HOME, put

START = "# BEGIN Outtray links"
END = "# END Outtray links"


def configure(text: str, binary: Path) -> str:
    rule = f"""{START}
protocol http
url ^http://127[.]0[.]0[.]1:8766/open/[0-9a-f]{{32}}/.*$
action launch --type=background "{binary}" open ${{URL}}
{END}"""
    if START not in text and END not in text:
        return rule + ("\n\n" + text if text else "\n")
    if (
        text.count(START) != 1
        or text.count(END) != 1
        or text.index(START) >= text.index(END)
    ):
        raise ValueError("Ambiguous Outtray section in open-actions.conf")
    return text[: text.index(START)] + rule + text[text.index(END) + len(END) :]


if __name__ == "__main__":
    target = HOME / ".config/kitty/open-actions.conf"
    if not BIN.is_file():
        raise SystemExit("Install Outtray first")
    put(target, configure(target.read_text() if target.exists() else "", BIN))
    print(target)
