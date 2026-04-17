import os, pathlib
directory = pathlib.Path(r"d:\IS-Projects\knox\dev")
for path in directory.rglob("*"):
    if path.is_file() and path.suffix in [".py", ".md"]:
        text = path.read_text(encoding="utf-8")
        orig = text
        text = text.replace(".server/config.yaml", ".server/config.yaml")
        text = text.replace(".server/ignore.txt", ".server/ignore.txt")
        # Also fix a known case in README.md from ".server/ignore.txt" to "./.server/ignore.txt" or similar
        text = text.replace('".server/ignore.txt"', '".server/ignore.txt"')
        if text != orig:
            path.write_text(text, encoding="utf-8")
            print("Updated", path)
