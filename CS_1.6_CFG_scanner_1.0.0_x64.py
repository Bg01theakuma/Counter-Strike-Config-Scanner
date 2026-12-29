from pathlib import Path

SUSPICIOUS = ["rcon_password", "bind ", "alias ", "connect ", "quit"]

folder = Path(input("Folder to scan: "))
found = 0

for file in folder.rglob("*.cfg"):
    lines = file.read_text(errors="ignore").splitlines()
    for number, line in enumerate(lines, start=1):
        for word in SUSPICIOUS:
            if word in line.lower():
                print(f"{file} line {number}: '{word.strip()}' -> {line.strip()}")
                found += 1

print(f"Done. {found} lines to check.")