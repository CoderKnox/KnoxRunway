import os, pathlib
# Undo the damage in .venv and .builds
directory = pathlib.Path(r"d:\IS-Projects\knox\dev")
target_dirs = [directory / ".venv", directory / ".builds"]

for tdir in target_dirs:
    if not tdir.exists():
        continue
    for path in tdir.rglob("*"):
        if path.is_file() and path.suffix in [".py"]:
            try:
                text = path.read_text(encoding="utf-8")
                orig = text
                # We accidentally replaced ".ignore" with ".server/ignore.txt"
                text = text.replace(".server/ignore.txt", ".ignore")
                
                # We accidentally replaced "deploy.yaml" with ".server/config.yaml"
                text = text.replace(".server/config.yaml", "deploy.yaml")
                
                if text != orig:
                    path.write_text(text, encoding="utf-8")
                    print("Restored", path)
            except Exception as e:
                pass
