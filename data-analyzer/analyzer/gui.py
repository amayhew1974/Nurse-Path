"""The desktop window: pick a report, click Run, get the Excel, dashboard and PowerPoint files."""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import traceback
from pathlib import Path


def open_path(path: Path) -> None:
    """Open a file or folder with the system's default app."""
    path = Path(path)
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except OSError:
        pass


def launch() -> int:
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
    except ImportError:
        print("The desktop window needs Tkinter, which isn't included in this Python install.\n"
              "Use the command line instead:  python -m analyzer run reports/sample_sales.toml\n"
              "(On Linux: sudo apt install python3-tk)", file=sys.stderr)
        return 1

    from .ai_summary import ai_available
    from .config import APP_DIR, ConfigError, list_reports, load_report
    from .pipeline import STAGES, run_report
    from .query import QueryError, describe_url, test_connection

    root = tk.Tk()
    root.title("Data Analyzer")
    root.geometry("760x620")
    root.minsize(640, 520)

    style = ttk.Style(root)
    if "clam" in style.theme_names() and sys.platform.startswith("linux"):
        style.theme_use("clam")
    style.configure("Title.TLabel", font=("Segoe UI", 18, "bold"))
    style.configure("Sub.TLabel", foreground="#666666")
    style.configure("Run.TButton", font=("Segoe UI", 12, "bold"), padding=(18, 10))
    style.configure("Stage.TLabel", font=("Segoe UI", 10, "bold"))
    style.configure("Horizontal.TProgressbar", background="#257de0", troughcolor="#e7e7e7", thickness=14)

    events: queue.Queue = queue.Queue()
    state = {"reports": list_reports(), "running": False, "last_output": None}

    frame = ttk.Frame(root, padding=20)
    frame.pack(fill="both", expand=True)
    frame.columnconfigure(1, weight=1)

    ttk.Label(frame, text="Data Analyzer", style="Title.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
    ttk.Label(frame, text="Query → Clean → Excel → Dashboard → PowerPoint, in one click.",
              style="Sub.TLabel").grid(row=1, column=0, columnspan=3, sticky="w", pady=(0, 16))

    ttk.Label(frame, text="Report:").grid(row=2, column=0, sticky="w")
    report_var = tk.StringVar()
    combo = ttk.Combobox(frame, textvariable=report_var, state="readonly")
    combo.grid(row=2, column=1, sticky="ew", padx=8)

    def refresh_reports(select: Path | None = None) -> None:
        names = []
        for p in state["reports"]:
            try:
                names.append(f"{load_report(p).name}  ({p.name})")
            except ConfigError:
                names.append(f"{p.name}  (settings problem)")
        combo["values"] = names
        if select is not None and select in state["reports"]:
            combo.current(state["reports"].index(select))
        elif names and not report_var.get():
            combo.current(0)
        show_details()

    def browse() -> None:
        f = filedialog.askopenfilename(title="Choose a report settings file", initialdir=APP_DIR / "reports",
                                       filetypes=[("Report settings", "*.toml")])
        if f:
            p = Path(f).resolve()
            if p not in state["reports"]:
                state["reports"].append(p)
            refresh_reports(p)

    ttk.Button(frame, text="Browse…", command=browse).grid(row=2, column=2, sticky="e")

    details = ttk.Label(frame, text="", style="Sub.TLabel", justify="left", wraplength=680)
    details.grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 10))

    def current_report() -> Path | None:
        i = combo.current()
        return state["reports"][i] if 0 <= i < len(state["reports"]) else None

    def show_details(*_) -> None:
        p = current_report()
        if not p:
            details.config(text="No reports found. Add a .toml file to the reports folder or click Browse.")
            return
        try:
            cfg = load_report(p)
            details.config(text=f"Database: {describe_url(cfg.database_url)}\n"
                                f"Results folder: {cfg.output_dir}")
        except ConfigError as exc:
            details.config(text=f"⚠ {exc}")

    combo.bind("<<ComboboxSelected>>", show_details)

    opts = ttk.Frame(frame)
    opts.grid(row=4, column=0, columnspan=3, sticky="w")
    open_var = tk.BooleanVar(value=True)
    ttk.Checkbutton(opts, text="Open the results folder when finished", variable=open_var).pack(side="left")
    ai_var = tk.BooleanVar(value=False)
    ai_box = ttk.Checkbutton(opts, text="Let Claude write the summary", variable=ai_var)
    ai_box.pack(side="left", padx=(20, 0))
    if not ai_available():
        ai_box.state(["disabled"])
        ai_hint = ttk.Label(frame, text="To let Claude write the summary, add ANTHROPIC_API_KEY to the .env file "
                                         "and restart.", style="Sub.TLabel")
        ai_hint.grid(row=9, column=0, columnspan=3, sticky="w", pady=(8, 0))

    buttons = ttk.Frame(frame)
    buttons.grid(row=5, column=0, columnspan=3, sticky="ew", pady=16)
    run_btn = ttk.Button(buttons, text="▶  Run analysis", style="Run.TButton")
    run_btn.pack(side="left")
    test_btn = ttk.Button(buttons, text="Test connection")
    test_btn.pack(side="left", padx=10)
    edit_btn = ttk.Button(buttons, text="Edit settings", command=lambda: current_report() and open_path(current_report()))
    edit_btn.pack(side="left")
    out_btn = ttk.Button(buttons, text="Open results",
                         command=lambda: open_path(state["last_output"] or (APP_DIR / "output")))
    out_btn.pack(side="right")

    stage_var = tk.StringVar(value="Ready.")
    ttk.Label(frame, textvariable=stage_var, style="Stage.TLabel").grid(row=6, column=0, columnspan=3, sticky="w")
    bar = ttk.Progressbar(frame, maximum=len(STAGES), mode="determinate")
    bar.grid(row=7, column=0, columnspan=3, sticky="ew", pady=(4, 10))

    log = tk.Text(frame, height=14, wrap="word", font=("Consolas", 10), relief="flat",
                  background="#f6f7f9", borderwidth=8)
    log.grid(row=8, column=0, columnspan=3, sticky="nsew")
    frame.rowconfigure(8, weight=1)
    log.configure(state="disabled")

    def write(line: str) -> None:
        log.configure(state="normal")
        log.insert("end", line + "\n")
        log.see("end")
        log.configure(state="disabled")

    def set_running(on: bool) -> None:
        state["running"] = on
        for b in (run_btn, test_btn, edit_btn):
            b.state(["disabled"] if on else ["!disabled"])
        combo.state(["disabled"] if on else ["readonly"])
        root.config(cursor="watch" if on else "")

    def worker(path: Path, use_ai: bool) -> None:
        try:
            result = run_report(path, lambda i, s, m: events.put(("progress", i, s, m)), use_ai=use_ai)
            events.put(("done", result))
        except (ConfigError, QueryError, ValueError) as exc:
            events.put(("error", str(exc)))
        except Exception:  # noqa: BLE001
            events.put(("error", traceback.format_exc()))

    def start_run() -> None:
        p = current_report()
        if not p or state["running"]:
            return
        log.configure(state="normal")
        log.delete("1.0", "end")
        log.configure(state="disabled")
        bar["value"] = 0
        set_running(True)
        write(f"Running {p.name}")
        threading.Thread(target=worker, args=(p, ai_var.get()), daemon=True).start()

    def start_test() -> None:
        p = current_report()
        if not p:
            return
        try:
            cfg = load_report(p)
            messagebox.showinfo("Connection OK", test_connection(cfg.database_url))
        except (ConfigError, QueryError) as exc:
            messagebox.showerror("Connection failed", str(exc))

    run_btn.config(command=start_run)
    test_btn.config(command=start_test)

    def poll() -> None:
        try:
            while True:
                ev = events.get_nowait()
                if ev[0] == "progress":
                    _, i, stage, msg = ev
                    bar["value"] = i + 0.5
                    stage_var.set(f"Step {i + 1} of {len(STAGES)}: {stage}")
                    write(f"  {msg}")
                elif ev[0] == "done":
                    res = ev[1]
                    bar["value"] = len(STAGES)
                    stage_var.set(f"Finished in {res.seconds:.1f} seconds.")
                    write(f"\nFiles saved to {res.output_dir}")
                    state["last_output"] = res.output_dir
                    set_running(False)
                    if open_var.get():
                        open_path(res.output_dir)
                elif ev[0] == "error":
                    stage_var.set("Stopped: see the message below.")
                    write(f"\nProblem: {ev[1]}")
                    set_running(False)
                    messagebox.showerror("Run stopped", str(ev[1])[:800])
        except queue.Empty:
            pass
        root.after(100, poll)

    refresh_reports()
    root.bind("<Return>", lambda _e: start_run())
    root.after(100, poll)
    root.mainloop()
    return 0
