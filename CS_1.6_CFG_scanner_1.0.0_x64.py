import tkinter as tk
from tkinter import filedialog
from pathlib import Path

SUSPICIOUS = ["rcon_password", "bind ", "alias ", "connect ", "quit"]

def scan():
    folder = filedialog.askdirectory()
    if not folder:
        return
    output.delete("1.0", tk.END)
    found = 0
    for file in Path(folder).rglob("*.cfg"):
        lines = file.read_text(errors="ignore").splitlines()
        for number, line in enumerate(lines, start=1):
            if any(word in line.lower() for word in SUSPICIOUS):
                output.insert(tk.END, f"{file.name} line {number}: {line.strip()}\n")
                found += 1
    output.insert(tk.END, f"\nDone. {found} lines to check.")

window = tk.Tk()
window.title("CFG Scanner")
tk.Button(window, text="Choose folder and scan", command=scan).pack(pady=10)
output = tk.Text(window, width=90, height=25)
output.pack(padx=10, pady=10)
window.mainloop()
