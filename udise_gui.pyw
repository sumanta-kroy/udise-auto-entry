import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import scrolledtext, messagebox

SCRIPT_DIR = r"C:\Users\sukin\Desktop\PY_Codes"
TARGET_SCRIPT = os.path.join(SCRIPT_DIR, "update_udise.py")
PAUSE_FLAG = os.path.join(SCRIPT_DIR, "PAUSE.flag")

class UdiseControlApp:
    def __init__(self, root):
        self.root = root
        self.root.title("UDISE+ Student Automation - Sukinda HSS")
        self.root.geometry("760x480")
        self.root.configure(bg="#f1f5f9")
        self.process = None
        self.is_paused = False

        # Ensure no leftover pause flag at startup
        self.clear_pause_flag()

        # Header
        header = tk.Label(
            root,
            text="UDISE+ Automated Student Profile Updater",
            font=("Segoe UI", 14, "bold"),
            bg="#1e293b",
            fg="white",
            pady=10
        )
        header.pack(fill="x")

        # Status Bar
        self.status_var = tk.StringVar(value="Status: Ready (Click Start to launch Chrome & UDISE+)")
        status_lbl = tk.Label(
            root,
            textvariable=self.status_var,
            font=("Segoe UI", 10, "bold"),
            bg="#e2e8f0",
            fg="#0f172a",
            anchor="w",
            padx=12,
            pady=6
        )
        status_lbl.pack(fill="x")

        # Button Frame
        btn_frame = tk.Frame(root, bg="#f1f5f9", pady=10)
        btn_frame.pack()

        self.start_btn = tk.Button(
            btn_frame,
            text="▶  Start",
            font=("Segoe UI", 11, "bold"),
            bg="#16a34a",
            fg="white",
            width=15,
            pady=6,
            command=self.start_program
        )
        self.start_btn.grid(row=0, column=0, padx=10)

        self.pause_btn = tk.Button(
            btn_frame,
            text="⏸  Pause",
            font=("Segoe UI", 11, "bold"),
            bg="#d97706",
            fg="white",
            width=15,
            pady=6,
            state="disabled",
            command=self.toggle_pause
        )
        self.pause_btn.grid(row=0, column=1, padx=10)

        self.stop_btn = tk.Button(
            btn_frame,
            text="⏹  Stop",
            font=("Segoe UI", 11, "bold"),
            bg="#dc2626",
            fg="white",
            width=15,
            pady=6,
            state="disabled",
            command=self.stop_program
        )
        self.stop_btn.grid(row=0, column=2, padx=10)

        # Live Progress Log Box
        self.log_box = scrolledtext.ScrolledText(
            root,
            font=("Consolas", 10),
            bg="#0f172a",
            fg="#e2e8f0",
            insertbackground="white",
            wrap="word",
            padx=10,
            pady=10
        )
        self.log_box.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def clear_pause_flag(self):
        if os.path.exists(PAUSE_FLAG):
            try:
                os.remove(PAUSE_FLAG)
            except Exception:
                pass

    def append_log(self, text):
        self.log_box.insert("end", text)
        self.log_box.see("end")

    def start_program(self):
        if self.process and self.process.poll() is None:
            return
        if not os.path.exists(TARGET_SCRIPT):
            messagebox.showerror("Missing File", f"Could not find:\n{TARGET_SCRIPT}")
            return

        self.clear_pause_flag()
        self.is_paused = False
        self.log_box.delete("1.0", "end")
        self.append_log("Launching UDISE+ automation...\n")
        self.status_var.set("Status: Running...")

        self.start_btn.config(state="disabled")
        self.pause_btn.config(state="normal", text="⏸  Pause", bg="#d97706")
        self.stop_btn.config(state="normal")

        # Run python -u (unbuffered) so every print() shows immediately in the log window
        creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self.process = subprocess.Popen(
            [sys.executable, "-u", TARGET_SCRIPT],
            cwd=SCRIPT_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creation_flags
        )
        threading.Thread(target=self.read_output, daemon=True).start()

    def read_output(self):
        for line in self.process.stdout:
            self.root.after(0, self.append_log, line)
        code = self.process.wait()
        self.root.after(0, self.on_process_exit, code)

    def on_process_exit(self, code):
        self.clear_pause_flag()
        self.is_paused = False
        self.start_btn.config(state="normal")
        self.pause_btn.config(state="disabled", text="⏸  Pause", bg="#d97706")
        self.stop_btn.config(state="disabled")
        self.status_var.set(f"Status: Finished / Stopped (Exit code: {code})")
        self.append_log(f"\n--- Process ended (Exit code: {code}) ---\n")

    def toggle_pause(self):
        if not self.process or self.process.poll() is not None:
            return
        if not self.is_paused:
            with open(PAUSE_FLAG, "w") as f:
                f.write("PAUSED")
            self.is_paused = True
            self.pause_btn.config(text="▶  Resume", bg="#2563eb")
            self.status_var.set("Status: Pausing after current student finishes...")
            self.append_log("\n[GUI] Pause requested — will hold safely before next student.\n")
        else:
            self.clear_pause_flag()
            self.is_paused = False
            self.pause_btn.config(text="⏸  Pause", bg="#d97706")
            self.status_var.set("Status: Running...")
            self.append_log("[GUI] Resumed!\n")

    def stop_program(self):
        if self.process and self.process.poll() is None:
            self.clear_pause_flag()
            self.process.terminate()
            self.status_var.set("Status: Stopped by user")
            self.append_log("\n[GUI] Program stopped by user.\n")

    def on_close(self):
        self.stop_program()
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    app = UdiseControlApp(root)
    root.mainloop()