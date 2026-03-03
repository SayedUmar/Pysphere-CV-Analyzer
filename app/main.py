import os

import customtkinter as ctk
from tkinter import messagebox, filedialog

import requests
from PyPDF2 import PdfReader
from bs4 import BeautifulSoup
import docx

try:
    # Normal case: package import (works for `python -m app.main` and PyInstaller build)
    from app.cv_analyzer import analyze_cv_against_job
except ImportError:  # pragma: no cover
    # Fallback for running as a plain script: `python app\\main.py`
    from cv_analyzer import analyze_cv_against_job  # type: ignore[no-redef]


ACCENT_COLOR = "#1DB954"  # green
ACCENT_HOVER_COLOR = "#1ED760"
BACKGROUND_COLOR = "#121212"
CARD_COLOR = "#181818"
TEXT_MUTED = "#B3B3B3"

MAX_TEXT_CHARS = 60_000


def _extract_text_from_docx(path: str) -> str:
    document = docx.Document(path)
    text = "\n".join(p.text for p in document.paragraphs if p.text)
    return text[:MAX_TEXT_CHARS]


def _extract_text_from_pdf(path: str) -> str:
    reader = PdfReader(path)
    chunks = []
    for page in reader.pages:
        text = page.extract_text() or ""
        chunks.append(text)
    return "\n".join(chunks)[:MAX_TEXT_CHARS]


def _extract_text_from_url(url: str) -> str:
    response = requests.get(url, timeout=20)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    for element in soup(["script", "style", "noscript"]):
        element.extract()

    text = soup.get_text(separator=" ")
    clean = " ".join(text.split())
    return clean[:MAX_TEXT_CHARS]


class CvCheckerApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()

        self.cv_text: str = ""
        self.cv_filename: str | None = None

        self.title("CV Analyzer")
        self.geometry("1250x820")
        self.minsize(900, 600)

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")

        self.configure(fg_color=BACKGROUND_COLOR)

        self._build_layout()

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=0)
        self.grid_rowconfigure(2, weight=1)

        header_frame = ctk.CTkFrame(self, fg_color=BACKGROUND_COLOR)
        header_frame.grid(row=0, column=0, sticky="ew", padx=20, pady=(15, 5))
        header_frame.grid_columnconfigure(0, weight=1)

        header = ctk.CTkLabel(
            header_frame,
            text="CV Analyzer",
            font=ctk.CTkFont(size=26, weight="bold"),
        )
        header.grid(row=0, column=0, sticky="w")

        subtitle = ctk.CTkLabel(
            header_frame,
            text="Upload your CV and provide a job posting link. Get tailored suggestions instantly.",
            font=ctk.CTkFont(size=14),
            text_color=TEXT_MUTED,
        )
        subtitle.grid(row=1, column=0, sticky="w", pady=(2, 0))

        input_frame = ctk.CTkFrame(self, fg_color=BACKGROUND_COLOR)
        input_frame.grid(row=1, column=0, sticky="ew", padx=20, pady=(10, 4))
        input_frame.grid_columnconfigure(0, weight=1)
        input_frame.grid_columnconfigure(1, weight=1)
        input_frame.grid_propagate(False)
        input_frame.configure(height=175)

        cv_card = ctk.CTkFrame(
            input_frame,
            fg_color=CARD_COLOR,
            corner_radius=12,
        )
        cv_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        cv_card.grid_columnconfigure(0, weight=1)

        cv_title = ctk.CTkLabel(
            cv_card,
            text="CV file",
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        cv_title.grid(row=0, column=0, sticky="w", padx=15, pady=(12, 4))

        cv_subtitle = ctk.CTkLabel(
            cv_card,
            text="Select a .pdf or .docx CV. The text will be read automatically.",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_MUTED,
        )
        cv_subtitle.grid(row=1, column=0, sticky="w", padx=15)

        self.cv_status_label = ctk.CTkLabel(
            cv_card,
            text="No CV file selected",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_MUTED,
        )
        self.cv_status_label.grid(row=2, column=0, sticky="w", padx=15, pady=(8, 6))

        cv_button = ctk.CTkButton(
            cv_card,
            text="Choose CV file",
            command=self._on_select_cv_file,
            fg_color=ACCENT_COLOR,
            hover_color=ACCENT_HOVER_COLOR,
        )
        cv_button.grid(row=3, column=0, sticky="w", padx=15, pady=(4, 14))

        job_card = ctk.CTkFrame(
            input_frame,
            fg_color=CARD_COLOR,
            corner_radius=12,
        )
        job_card.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        job_card.grid_columnconfigure(0, weight=1)
        job_card.grid_columnconfigure(1, weight=0)

        job_title = ctk.CTkLabel(
            job_card,
            text="Job posting link",
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        job_title.grid(row=0, column=0, sticky="w", padx=15, pady=(12, 4), columnspan=2)

        job_subtitle = ctk.CTkLabel(
            job_card,
            text="Paste a URL to the job posting. The page text will be analyzed.",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_MUTED,
        )
        job_subtitle.grid(row=1, column=0, sticky="w", padx=15, pady=(0, 4), columnspan=2)

        self.job_url_entry = ctk.CTkEntry(
            job_card,
            placeholder_text="https://example.com/job-posting",
        )
        self.job_url_entry.grid(row=2, column=0, sticky="ew", padx=(15, 8), pady=(6, 10))

        analyze_button = ctk.CTkButton(
            job_card,
            text="Analyze",
            command=self._on_analyze_click,
            fg_color=ACCENT_COLOR,
            hover_color=ACCENT_HOVER_COLOR,
        )
        analyze_button.grid(row=2, column=1, sticky="e", padx=(0, 15), pady=(6, 10))

        self.score_label = ctk.CTkLabel(
            job_card,
            text="Relevance score: N/A",
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        self.score_label.grid(row=3, column=0, sticky="w", padx=15, pady=(0, 12), columnspan=2)

        clear_button = ctk.CTkButton(
            job_card,
            text="Clear all",
            command=self._on_clear_click,
            fg_color="#404040",
            hover_color="#5c5c5c",
        )
        clear_button.grid(row=3, column=1, sticky="e", padx=(0, 15), pady=(0, 12))

        output_frame = ctk.CTkFrame(self, fg_color=CARD_COLOR, corner_radius=16)
        output_frame.grid(row=2, column=0, sticky="nsew", padx=20, pady=(4, 20))
        output_frame.grid_rowconfigure(1, weight=1)
        output_frame.grid_columnconfigure(0, weight=1)

        result_label = ctk.CTkLabel(
            output_frame,
            text="Suggestions",
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        result_label.grid(row=0, column=0, sticky="w", padx=15, pady=(12, 6))

        self.result_textbox = ctk.CTkTextbox(
            output_frame,
            wrap="word",
            fg_color="#101010",
            text_color="white",
            font=ctk.CTkFont(family="Segoe UI", size=15),
        )
        self.result_textbox.grid(
            row=1,
            column=0,
            padx=15,
            pady=(0, 15),
            sticky="nsew",
        )
        # Improve readability (padding + line spacing) using the underlying Tk Text widget.
        try:
            self.result_textbox._textbox.configure(  # type: ignore[attr-defined]
                padx=14,
                pady=12,
                spacing1=4,
                spacing2=2,
                spacing3=4,
            )
        except Exception:  # noqa: BLE001
            pass
        self.result_textbox.configure(state="disabled")

    def _on_select_cv_file(self) -> None:
        file_path = filedialog.askopenfilename(
            title="Select CV file",
            filetypes=(
                ("CV files", "*.pdf *.docx"),
                ("PDF files", "*.pdf"),
                ("Word documents", "*.docx"),
                ("All files", "*.*"),
            ),
        )

        if not file_path:
            return

        try:
            if file_path.lower().endswith(".pdf"):
                text = _extract_text_from_pdf(file_path)
            elif file_path.lower().endswith(".docx"):
                text = _extract_text_from_docx(file_path)
            else:
                raise ValueError("Unsupported file type. Please select a PDF or Word (.docx) file.")

            if not text.strip():
                raise ValueError("No readable text found in the selected file.")

        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Failed to read CV", f"Could not read the selected file:\n{exc}")
            return

        self.cv_text = text
        self.cv_filename = os.path.basename(file_path)

        self.cv_status_label.configure(
            text=f"Loaded: {self.cv_filename}",
            text_color=ACCENT_COLOR,
        )

    def _on_analyze_click(self) -> None:
        if not self.cv_text.strip():
            messagebox.showwarning("Missing CV", "Please select a CV file first.")
            return

        url = self.job_url_entry.get().strip()
        if not url:
            messagebox.showwarning(
                "Missing job posting link",
                "Please paste a URL to the job posting.",
            )
            return

        if not (url.startswith("http://") or url.startswith("https://")):
            url = "https://" + url

        try:
            job_text = _extract_text_from_url(url)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(
                "Failed to load job posting",
                f"Could not fetch or read the job posting page:\n{exc}",
            )
            return

        result = analyze_cv_against_job(self.cv_text, job_text)

        self.score_label.configure(text=f"Relevance score: {result.relevance_score}%")

        displayed_text = f"{result.summary}\n\n{result.suggestions}"

        self.result_textbox.configure(state="normal")
        self.result_textbox.delete("1.0", "end")
        self.result_textbox.insert("1.0", displayed_text)
        self.result_textbox.configure(state="disabled")

    def _on_clear_click(self) -> None:
        self.cv_text = ""
        self.cv_filename = None
        self.cv_status_label.configure(
            text="No CV file selected",
            text_color=TEXT_MUTED,
        )
        self.job_url_entry.delete(0, "end")
        self.result_textbox.configure(state="normal")
        self.result_textbox.delete("1.0", "end")
        self.result_textbox.configure(state="disabled")
        self.score_label.configure(text="Relevance score: N/A")


def main() -> None:
    app = CvCheckerApp()
    app.mainloop()


if __name__ == "__main__":
    main()

