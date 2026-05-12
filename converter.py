import queue
import shutil
import subprocess
import threading
from pathlib import Path
from tkinter import BooleanVar, StringVar, Tk, filedialog, messagebox
from tkinter import ttk


APP_TITLE = "MP4 to MP3 변환기"
BITRATES = ("128k", "192k", "256k", "320k")


def find_ffmpeg() -> str | None:
    bundled = Path(__file__).resolve().parent / "tools" / "ffmpeg" / "bin" / "ffmpeg.exe"
    if bundled.exists():
        return str(bundled)
    return shutil.which("ffmpeg")


def build_output_path(source: Path, output_dir: Path, custom_name: str) -> Path:
    filename = custom_name.strip() or source.stem
    if filename.lower().endswith(".mp3"):
        filename = filename[:-4]
    return output_dir / f"{filename}.mp3"


class ConverterApp:
    def __init__(self, root: Tk) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("700x470")
        self.root.minsize(640, 430)

        self.source_var = StringVar()
        self.output_dir_var = StringVar(value=str(Path.home() / "Music"))
        self.output_name_var = StringVar()
        self.bitrate_var = StringVar(value="192k")
        self.overwrite_var = BooleanVar(value=False)
        self.status_var = StringVar(value="MP4 파일을 선택하면 변환을 시작할 수 있습니다.")
        self.ffmpeg_var = StringVar(value=find_ffmpeg() or "ffmpeg를 찾을 수 없습니다.")

        self.events: queue.Queue[tuple[str, str]] = queue.Queue()
        self.worker: threading.Thread | None = None

        self._build_ui()
        self.root.after(150, self._drain_events)

    def _build_ui(self) -> None:
        self.root.configure(bg="#f5f2ec")
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#f5f2ec")
        style.configure("Panel.TFrame", background="#ffffff", relief="flat")
        style.configure("TLabel", background="#f5f2ec", foreground="#211f1c", font=("Malgun Gothic", 10))
        style.configure("Title.TLabel", font=("Malgun Gothic", 20, "bold"), foreground="#151515", background="#f5f2ec")
        style.configure("Hint.TLabel", font=("Malgun Gothic", 9), foreground="#6c665d", background="#f5f2ec")
        style.configure("Panel.TLabel", background="#ffffff", foreground="#211f1c", font=("Malgun Gothic", 10))
        style.configure("TButton", font=("Malgun Gothic", 10), padding=(12, 8))
        style.configure("Accent.TButton", font=("Malgun Gothic", 11, "bold"), padding=(16, 10))
        style.configure("TEntry", padding=8)
        style.configure("Horizontal.TProgressbar", troughcolor="#e7e1d7", background="#1f7a5f")

        main = ttk.Frame(self.root, padding=24)
        main.pack(fill="both", expand=True)

        header = ttk.Frame(main)
        header.pack(fill="x")
        ttk.Label(header, text=APP_TITLE, style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            header,
            text="로컬 PC에서 MP4 영상의 오디오만 추출해 MP3 파일로 저장합니다.",
            style="Hint.TLabel",
        ).pack(anchor="w", pady=(6, 18))

        panel = ttk.Frame(main, style="Panel.TFrame", padding=18)
        panel.pack(fill="both", expand=True)

        self._file_row(panel, "MP4 파일", self.source_var, self._choose_source, 0)
        self._file_row(panel, "저장 폴더", self.output_dir_var, self._choose_output_dir, 1)

        ttk.Label(panel, text="저장 파일명", style="Panel.TLabel").grid(row=2, column=0, sticky="w", pady=(14, 4))
        ttk.Entry(panel, textvariable=self.output_name_var).grid(row=2, column=1, sticky="ew", padx=(10, 10), pady=(14, 4))
        ttk.Label(panel, text=".mp3", style="Panel.TLabel").grid(row=2, column=2, sticky="w", pady=(14, 4))

        ttk.Label(panel, text="음질", style="Panel.TLabel").grid(row=3, column=0, sticky="w", pady=(14, 4))
        bitrate = ttk.Combobox(panel, textvariable=self.bitrate_var, values=BITRATES, state="readonly", width=12)
        bitrate.grid(row=3, column=1, sticky="w", padx=(10, 0), pady=(14, 4))
        ttk.Checkbutton(panel, text="같은 이름의 MP3가 있으면 덮어쓰기", variable=self.overwrite_var).grid(
            row=4, column=1, sticky="w", padx=(10, 0), pady=(14, 4)
        )

        ttk.Label(panel, text="변환 엔진", style="Panel.TLabel").grid(row=5, column=0, sticky="w", pady=(14, 4))
        ttk.Label(panel, textvariable=self.ffmpeg_var, style="Panel.TLabel").grid(
            row=5, column=1, columnspan=2, sticky="ew", padx=(10, 0), pady=(14, 4)
        )

        self.progress = ttk.Progressbar(panel, mode="indeterminate")
        self.progress.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(24, 8))
        ttk.Label(panel, textvariable=self.status_var, style="Panel.TLabel").grid(row=7, column=0, columnspan=3, sticky="w")

        actions = ttk.Frame(panel, style="Panel.TFrame")
        actions.grid(row=8, column=0, columnspan=3, sticky="e", pady=(24, 0))
        ttk.Button(actions, text="초기화", command=self._reset).pack(side="left", padx=(0, 8))
        self.convert_button = ttk.Button(actions, text="MP3로 변환", style="Accent.TButton", command=self._start_conversion)
        self.convert_button.pack(side="left")

        panel.columnconfigure(1, weight=1)

    def _file_row(self, parent: ttk.Frame, label: str, variable: StringVar, command, row: int) -> None:
        ttk.Label(parent, text=label, style="Panel.TLabel").grid(row=row, column=0, sticky="w", pady=(0, 10))
        ttk.Entry(parent, textvariable=variable).grid(row=row, column=1, sticky="ew", padx=(10, 10), pady=(0, 10))
        ttk.Button(parent, text="찾기", command=command).grid(row=row, column=2, sticky="ew", pady=(0, 10))

    def _choose_source(self) -> None:
        filename = filedialog.askopenfilename(
            title="MP4 파일 선택",
            filetypes=(("MP4 video", "*.mp4"), ("Video files", "*.mp4 *.m4v *.mov"), ("All files", "*.*")),
        )
        if not filename:
            return
        source = Path(filename)
        self.source_var.set(str(source))
        self.output_name_var.set(source.stem)
        self.status_var.set("변환할 준비가 되었습니다.")

    def _choose_output_dir(self) -> None:
        dirname = filedialog.askdirectory(title="저장 폴더 선택")
        if dirname:
            self.output_dir_var.set(dirname)

    def _reset(self) -> None:
        self.source_var.set("")
        self.output_name_var.set("")
        self.status_var.set("MP4 파일을 선택하면 변환을 시작할 수 있습니다.")

    def _start_conversion(self) -> None:
        if self.worker and self.worker.is_alive():
            return

        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            messagebox.showerror(
                APP_TITLE,
                "ffmpeg를 찾을 수 없습니다.\n\nREADME.md의 설치 방법을 참고해 ffmpeg를 설치한 뒤 다시 실행하세요.",
            )
            return

        source = Path(self.source_var.get().strip())
        output_dir = Path(self.output_dir_var.get().strip())
        if not source.exists() or not source.is_file():
            messagebox.showwarning(APP_TITLE, "변환할 MP4 파일을 먼저 선택하세요.")
            return
        if source.suffix.lower() not in {".mp4", ".m4v", ".mov"}:
            messagebox.showwarning(APP_TITLE, "MP4, M4V, MOV 형식의 영상 파일을 선택하세요.")
            return

        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = build_output_path(source, output_dir, self.output_name_var.get())
        if output_path.exists() and not self.overwrite_var.get():
            messagebox.showwarning(APP_TITLE, "같은 이름의 MP3 파일이 이미 있습니다. 덮어쓰기를 선택하거나 파일명을 바꾸세요.")
            return

        self.convert_button.configure(state="disabled")
        self.progress.start(12)
        self.status_var.set("변환 중입니다. 영상 길이에 따라 시간이 걸릴 수 있습니다.")
        self.worker = threading.Thread(target=self._convert, args=(ffmpeg, source, output_path), daemon=True)
        self.worker.start()

    def _convert(self, ffmpeg: str, source: Path, output_path: Path) -> None:
        command = [
            ffmpeg,
            "-y" if self.overwrite_var.get() else "-n",
            "-i",
            str(source),
            "-vn",
            "-codec:a",
            "libmp3lame",
            "-b:a",
            self.bitrate_var.get(),
            str(output_path),
        ]
        try:
            result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
        except OSError as exc:
            self.events.put(("error", f"변환 엔진 실행에 실패했습니다: {exc}"))
            return

        if result.returncode == 0:
            self.events.put(("done", f"완료: {output_path}"))
        else:
            detail = result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "알 수 없는 오류"
            self.events.put(("error", f"변환 실패: {detail}"))

    def _drain_events(self) -> None:
        try:
            while True:
                event, message = self.events.get_nowait()
                self.progress.stop()
                self.convert_button.configure(state="normal")
                self.status_var.set(message)
                if event == "done":
                    messagebox.showinfo(APP_TITLE, message)
                elif event == "error":
                    messagebox.showerror(APP_TITLE, message)
        except queue.Empty:
            pass
        self.root.after(150, self._drain_events)


def main() -> None:
    root = Tk()
    ConverterApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
