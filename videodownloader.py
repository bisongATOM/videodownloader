#!/usr/bin/env python3
import os
import threading
import math
import traceback
from tkinter import (
    Tk, StringVar, IntVar, ttk, Label, Entry, Button, messagebox,
    filedialog, LEFT, RIGHT, X, N, S, E, W
)
from pytube import YouTube
from pytube.exceptions import RegexMatchError, VideoUnavailable

# Helper and callbacks

class DownloaderUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Video Downloader — KukuTamu Tool")
        self.root.geometry("720x380")
        self.root.resizable(False, False)

        # Variables
        self.url_var = StringVar()
        self.save_path = StringVar(value=os.path.expanduser("~"))
        self.status_var = StringVar(value="Enter a YouTube URL and click 'Fetch'.")

        self.streams = []  # holds (stream, label) tuples
        self.selected_stream_index = IntVar(value=-1)

        # Layout
        self._build_ui()

        # For progress calculation
        self.current_stream_filesize = 0

    def _build_ui(self):
        pad = {"padx": 10, "pady": 8}

        # URL input
        Label(self.root, text="Video URL:").grid(row=0, column=0, sticky=W, **pad)
        Entry(self.root, textvariable=self.url_var, width=72).grid(row=0, column=1, columnspan=3, sticky=W, **pad)

        Button(self.root, text="Fetch", width=12, command=self.on_fetch).grid(row=0, column=4, sticky=E, **pad)

        # Title / Info labels
        Label(self.root, text="Title:").grid(row=1, column=0, sticky=W, **pad)
        self.title_label = Label(self.root, text="—", wraplength=520, anchor="w", justify=LEFT)
        self.title_label.grid(row=1, column=1, columnspan=4, sticky=W, **pad)

        Label(self.root, text="Channel:").grid(row=2, column=0, sticky=W, **pad)
        self.author_label = Label(self.root, text="—", anchor="w")
        self.author_label.grid(row=2, column=1, columnspan=4, sticky=W, **pad)

        # Streams combobox
        Label(self.root, text="Available Formats / Resolutions:").grid(row=3, column=0, sticky=W, **pad)
        self.stream_combo = ttk.Combobox(self.root, state="readonly", width=68)
        self.stream_combo.grid(row=3, column=1, columnspan=3, sticky=W, **pad)
        self.stream_combo.bind("<<ComboboxSelected>>", self.on_stream_select)

        Button(self.root, text="Refresh Streams", width=16, command=self.refresh_streams).grid(row=3, column=4, **pad)

        # Save folder
        Label(self.root, text="Save to:").grid(row=4, column=0, sticky=W, **pad)
        self.save_label = Label(self.root, textvariable=self.save_path, anchor="w")
        self.save_label.grid(row=4, column=1, columnspan=3, sticky=W, **pad)
        Button(self.root, text="Choose Folder", width=16, command=self.choose_folder).grid(row=4, column=4, **pad)

        # Download controls
        self.download_button = Button(self.root, text="Download", width=20, command=self.on_download)
        self.download_button.grid(row=5, column=1, sticky=W, **pad)

        self.open_folder_button = Button(self.root, text="Open Save Folder", width=16, command=self.open_save_folder)
        self.open_folder_button.grid(row=5, column=2, sticky=W, **pad)

        # Progressbar
        self.progress = ttk.Progressbar(self.root, orient='horizontal', length=520, mode='determinate')
        self.progress.grid(row=6, column=0, columnspan=5, padx=10, pady=(6, 2))

        # Status
        self.status_label = Label(self.root, textvariable=self.status_var, anchor="w", justify=LEFT)
        self.status_label.grid(row=7, column=0, columnspan=5, sticky=W, padx=10, pady=(2, 10))

        # make grid weights (some control over stretching)
        for c in range(5):
            self.root.grid_columnconfigure(c, weight=1)

    
    # UI actions
  
    def on_fetch(self):
        url = self.url_var.get().strip()
        if not url:
            messagebox.showinfo("Input needed", "Please enter a YouTube video URL.")
            return

        self.set_status("Fetching video info...")
        self.clear_streams_ui()
        threading.Thread(target=self.fetch_video_info, args=(url,), daemon=True).start()

    def fetch_video_info(self, url):
        try:
            yt = YouTube(url, on_progress_callback=self.on_progress, on_complete_callback=self.on_complete)
            title = yt.title
            author = yt.author
            self._set_label_text(self.title_label, title)
            self._set_label_text(self.author_label, author)
            # Build available streams list (combined progressive and adaptive with audio/video info)
            streams = yt.streams.filter(progressive=True).order_by('resolution').desc()
            # Also include adaptive muxed (video-only) streams optionally
            adaptive_video = yt.streams.filter(adaptive=True, only_video=True).order_by('resolution').desc()
            # Merge lists but prevent duplicates
            stream_list = []
            seen_itags = set()
            for s in streams:
                if s.itag not in seen_itags:
                    stream_list.append(s)
                    seen_itags.add(s.itag)
            for s in adaptive_video:
                if s.itag not in seen_itags:
                    stream_list.append(s)
                    seen_itags.add(s.itag)

            if not stream_list:
                self.set_status("No downloadable streams were found.")
                return

            # Prepare labels for combobox
            labelled = []
            for s in stream_list:
                kb = self._human_filesize(s.filesize or 0)
                # label examples: "itag 22 — 720p — mp4 — progressive — 5.2 MB"
                kind = "progressive" if s.is_progressive else "adaptive"
                res = s.resolution or f"{s.abr or ''}"
                mime = s.mime_type or ""
                label = f"itag {s.itag} — {res} — {mime} — {kind} — {kb}"
                labelled.append(label)
            self.streams = list(zip(stream_list, labelled))
            # Update combobox in main thread
            self._set_streams_in_ui([lbl for (_, lbl) in self.streams])
            self.set_status(f"Found {len(self.streams)} stream(s). Select one and click Download.")
        except RegexMatchError:
            self.set_status("That doesn't look like a valid YouTube URL.")
            messagebox.showerror("Invalid URL", "Could not parse the provided URL as a YouTube video link.")
        except VideoUnavailable:
            self.set_status("Video is unavailable on YouTube.")
            messagebox.showerror("Unavailable", "The requested YouTube video is unavailable.")
        except Exception as e:
            traceback.print_exc()
            self.set_status("Failed to fetch video info. See error.")
            messagebox.showerror("Error", f"An error occurred while fetching video info:\n{e}")

    def refresh_streams(self):
        # Re-fetch streams for currently entered URL
        if not self.url_var.get().strip():
            messagebox.showinfo("Input needed", "Please enter a YouTube video URL first.")
            return
        self.on_fetch()

    def choose_folder(self):
        folder = filedialog.askdirectory(initialdir=self.save_path.get(), title="Select folder to save downloads")
        if folder:
            self.save_path.set(folder)

    def open_save_folder(self):
        folder = self.save_path.get()
        if not os.path.isdir(folder):
            messagebox.showinfo("Folder not found", "The save folder doesn't exist.")
            return
        # open folder in file explorer
        try:
            if os.name == 'nt':
                os.startfile(folder)
            elif os.name == 'posix':
                # mac os x / linux
                try:
                    os.system(f'xdg-open "{folder}"')
                except Exception:
                    os.system(f'open "{folder}"')
            else:
                messagebox.showinfo("Not supported", "Opening folder is not supported on this OS.")
        except Exception as e:
            messagebox.showerror("Error", f"Could not open folder: {e}")

    def on_stream_select(self, event=None):
        idx = self.stream_combo.current()
        self.selected_stream_index.set(idx)

    def on_download(self):
        idx = self.stream_combo.current()
        if idx is None or idx < 0 or idx >= len(self.streams):
            messagebox.showinfo("Select stream", "Please select a stream (format/resolution) first.")
            return
        url = self.url_var.get().strip()
        if not url:
            messagebox.showinfo("Input needed", "Please enter a YouTube video URL.")
            return
        chosen_stream = self.streams[idx][0]
        save_dir = self.save_path.get()
        # confirm save folder exists
        if not os.path.isdir(save_dir):
            try:
                os.makedirs(save_dir, exist_ok=True)
            except Exception as e:
                messagebox.showerror("Folder error", f"Could not create save directory: {e}")
                return

        # start download thread
        self.progress['value'] = 0
        self.current_stream_filesize = chosen_stream.filesize or 0
        self.download_button.config(state="disabled")
        self.set_status(f"Starting download: {self.streams[idx][1]}")
        threading.Thread(target=self.download_stream, args=(url, chosen_stream, save_dir), daemon=True).start()

    def download_stream(self, url, stream, save_dir):
        try:
            # We create a fresh YouTube object with callbacks so progress events are wired correctly
            yt = YouTube(url, on_progress_callback=self.on_progress, on_complete_callback=self.on_complete)
            # Find the same stream by itag (to ensure correct binding to this YouTube instance)
            s = yt.streams.get_by_itag(stream.itag)
            if s is None:
                self.set_status("Failed to find the selected stream on the video. Try refreshing streams.")
                self.download_button.config(state="normal")
                return

            filename = s.default_filename
            target_path = os.path.join(save_dir, filename)

            # Check for file exists and propose renaming
            if os.path.exists(target_path):
                base, ext = os.path.splitext(filename)
                # create a unique filename
                counter = 1
                newname = f"{base}({counter}){ext}"
                while os.path.exists(os.path.join(save_dir, newname)):
                    counter += 1
                    newname = f"{base}({counter}){ext}"
                filename = newname
                target_path = os.path.join(save_dir, filename)

            # Update stored total filesize
            self.current_stream_filesize = s.filesize or 0

            # Perform download
            s.download(output_path=save_dir, filename=filename)
            # on_complete will fire
        except Exception as e:
            traceback.print_exc()
            self.set_status("Download failed. See error.")
            messagebox.showerror("Download error", f"An error occurred during download:\n{e}")
        finally:
            self.download_button.config(state="normal")

   
    # pytube callbacks
   
    def on_progress(self, stream, chunk, bytes_remaining):
        try:
            total = stream.filesize or self.current_stream_filesize or 0
            bytes_downloaded = total - bytes_remaining
            percent = (bytes_downloaded / total * 100) if total > 0 else 0
            # Update progress bar on main thread
            self.root.after(0, lambda: self.progress.set(percent) if hasattr(self.progress, 'set') else self.progress.configure(value=percent))
            self.set_status(f"Downloading... {percent:.2f}% ({self._human_filesize(bytes_downloaded)} / {self._human_filesize(total)})")
        except Exception:
            pass  # don't crash on progress update errors

    def on_complete(self, stream, file_path):
        # Called when pytube considers download complete.
        # Note: pytube sometimes returns only stream object and not path depending on version.
        self.set_status("Download complete.")
        messagebox.showinfo("Done", "Download finished successfully!")

   
    # UI helpers
 
    def _set_label_text(self, label_widget, text):
        self.root.after(0, lambda: label_widget.config(text=text))

    def set_status(self, text):
        self.root.after(0, lambda: self.status_var.set(text))

    def _set_streams_in_ui(self, labels):
        def update():
            self.stream_combo['values'] = labels
            if labels:
                self.stream_combo.current(0)
        self.root.after(0, update)

    def clear_streams_ui(self):
        self._set_streams_in_ui([])
        self._set_label_text(self.title_label, "—")
        self._set_label_text(self.author_label, "—")
        self.set_status("")

    @staticmethod
    def _human_filesize(num, suffix='B'):
        # human readable filesize
        try:
            num = float(num)
        except Exception:
            return "0 B"
        for unit in ['','K','M','G','T','P','E','Z']:
            if abs(num) < 1024.0:
                return f"{num:3.1f} {unit}{suffix}"
            num /= 1024.0
        return f"{num:.1f} Y{suffix}"


# Run the App

def main():
    root = Tk()
    app = DownloaderUI(root)
    root.mainloop()

if __name__ == "__main__":
    main()
