
import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, messagebox, filedialog
import yt_dlp
import os
import threading
import subprocess
import urllib.request
import zipfile
import shutil
from pathlib import Path
import webbrowser
import json
import ssl
import certifi
import requests
from urllib3.util.retry import Retry
from requests.adapters import HTTPAdapter
import time
from ui_helpers import format_free_space, format_progress

class FlatButton(tk.Label):
    """Label-based button: tk.Button ignores background colours on macOS."""

    def __init__(self, parent, text, command, bg, fg, hover, font, padx=16, pady=10):
        super().__init__(parent, text=text, bg=bg, fg=fg, font=font, padx=padx, pady=pady, cursor="hand2")
        self._command, self._bg, self._fg, self._hover, self._enabled = command, bg, fg, hover, True
        self.bind("<Button-1>", lambda e: self._enabled and self._command())
        self.bind("<Enter>", lambda e: self._enabled and tk.Label.configure(self, bg=self._hover))
        self.bind("<Leave>", lambda e: tk.Label.configure(self, bg=self._bg))

    def set_colors(self, bg, fg, hover):
        self._bg, self._fg, self._hover = bg, fg, hover
        tk.Label.configure(self, bg=bg, fg=fg)

    def configure(self, cnf=None, **kw):
        state = kw.pop("state", None)
        if state is not None:
            self._enabled = state != "disabled"
            kw.update(fg=self._fg if self._enabled else "#6B7280", cursor="hand2" if self._enabled else "arrow")
        return tk.Label.configure(self, cnf, **kw)

    config = configure


class URLConverter:
    def __init__(self, root):
        self.root = root
        self.root.title("All Video Downloader")
        self.root.geometry("1180x820")
        self.root.minsize(980, 720)
        self.root.resizable(True, True)
        
        # FFmpeg path
        self.ffmpeg_path = None
        self.is_downloading = False
        
        # Config file path
        self.config_file = os.path.join(os.path.expanduser("~"), ".urlconverter_config.json")
        
        # Neutral dark theme
        self.colors = {
            'bg': '#111317', 'surface': '#1A1D23', 'field': '#22262E', 'border': '#2C313A',
            'text': '#E8EAED', 'text2': '#9AA0A6', 'text3': '#6B7280',
            'accent': '#3B82F6', 'accent_hover': '#2563EB',
            'success': '#22C55E', 'warning': '#F59E0B', 'error': '#EF4444',
            'primary': '#22262E', 'secondary': '#1A1D23',  # used by dialogs
        }
        self.font_family = tkfont.nametofont("TkDefaultFont").actual("family")
        self.mono = ("Menlo", 11) if sys.platform == "darwin" else ("Consolas", 10)

        # Configure root window
        self.root.configure(bg=self.colors['bg'])
        
        # Variables
        self.url_var = tk.StringVar()
        self.format_var = tk.StringVar(value="mp4")
        self.quality_var = tk.StringVar(value="4k")
        self.output_path = tk.StringVar()
        self.is_downloading = False
        self.advanced_mode = tk.BooleanVar(value=False)
        
        self.setup_ui()
        # Load saved settings
        self.load_config()
        # FFmpeg kontrolünü arka planda yap
        threading.Thread(target=self.check_ffmpeg_background, daemon=True).start()
        
    def font(self, size, weight="normal"):
        return (self.font_family, size, weight)

    def setup_ui(self):
        self.setup_styles()
        main = tk.Frame(self.root, bg=self.colors['bg'])
        main.pack(fill=tk.BOTH, expand=True, padx=24, pady=20)
        self.create_header(main)
        content = tk.Frame(main, bg=self.colors['bg'])
        content.pack(fill=tk.BOTH, expand=True, pady=(16, 0))
        content.columnconfigure(0, weight=5, uniform="col")
        content.columnconfigure(1, weight=6, uniform="col")
        content.rowconfigure(0, weight=1)
        self.create_left_panel(content).grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.create_right_panel(content).grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        self.output_path.set(os.path.join(os.path.expanduser("~"), "Downloads"))

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')
        c = self.colors
        style.configure('Accent.Horizontal.TProgressbar', troughcolor=c['field'], background=c['accent'],
                        bordercolor=c['field'], lightcolor=c['accent'], darkcolor=c['accent'], thickness=8)
        style.configure('Dark.Vertical.TScrollbar', troughcolor=c['field'], background=c['border'],
                        bordercolor=c['field'], arrowcolor=c['text2'], lightcolor=c['border'], darkcolor=c['border'])
        style.map('Dark.Vertical.TScrollbar', background=[('active', c['text3'])])

    def card(self, parent, title, expand=False):
        """Surface panel with a small caption; returns the inner frame (its first child is the caption)."""
        c = self.colors
        outer = tk.Frame(parent, bg=c['surface'], highlightthickness=1, highlightbackground=c['border'])
        outer.pack(fill=tk.BOTH if expand else tk.X, expand=expand, pady=(0, 12))
        inner = tk.Frame(outer, bg=c['surface'])
        inner.pack(fill=tk.BOTH, expand=True, padx=16, pady=14)
        tk.Label(inner, text=title.upper(), font=self.font(10, 'bold'),
                 bg=c['surface'], fg=c['text2']).pack(anchor=tk.W, pady=(0, 8))
        return inner

    def entry(self, parent, var):
        c = self.colors
        return tk.Entry(parent, textvariable=var, font=self.font(13), bg=c['field'], fg=c['text'],
                        insertbackground=c['text'], relief='flat', bd=0, highlightthickness=1,
                        highlightbackground=c['border'], highlightcolor=c['accent'])

    def text_area(self, parent, height=None):
        c = self.colors
        kw = {'height': height} if height else {}
        return tk.Text(parent, wrap=tk.WORD, bg=c['field'], fg=c['text'], font=self.mono, relief='flat', bd=0,
                       padx=10, pady=8, highlightthickness=0, insertbackground=c['text'], **kw)

    def choice_button(self, parent, text, command):
        c = self.colors
        return FlatButton(parent, text, command, c['field'], c['text2'], c['border'], self.font(12), padx=10, pady=9)

    def mark_selected(self, buttons, selected):
        c = self.colors
        for key, button in buttons.items():
            if key == selected:
                button.set_colors(c['accent'], 'white', c['accent_hover'])
            else:
                button.set_colors(c['field'], c['text2'], c['border'])

    def create_header(self, parent):
        c = self.colors
        bar = tk.Frame(parent, bg=c['bg'])
        bar.pack(fill=tk.X)
        tk.Label(bar, text="All Video Downloader", font=self.font(22, 'bold'),
                 bg=c['bg'], fg=c['text']).pack(side=tk.LEFT)
        tk.Label(bar, text="MP4 & MP3 from any link", font=self.font(12),
                 bg=c['bg'], fg=c['text2']).pack(side=tk.LEFT, padx=(12, 0), pady=(6, 0))
        tk.Label(bar, text="by Mert Aydıngüneş", font=self.font(11),
                 bg=c['bg'], fg=c['text3']).pack(side=tk.RIGHT, pady=(6, 0))

    def create_left_panel(self, parent):
        c = self.colors
        panel = tk.Frame(parent, bg=c['bg'])

        box = self.card(panel, "Video URL")
        url_entry = self.entry(box, self.url_var)
        url_entry.pack(fill=tk.X, ipady=9)
        self.create_context_menu(url_entry)

        box = self.card(panel, "Format")
        row = tk.Frame(box, bg=c['surface'])
        row.pack(fill=tk.X)
        self.format_buttons = {}
        for i, (value, text) in enumerate((("mp4", "MP4  ·  Video"), ("mp3", "MP3  ·  Audio only"))):
            button = self.choice_button(row, text, lambda v=value: self.select_format(v))
            button.grid(row=0, column=i, sticky="ew", padx=3)
            row.columnconfigure(i, weight=1, uniform="fmt")
            self.format_buttons[value] = button

        box = self.card(panel, "Quality")
        self.quality_label = box.winfo_children()[0]
        self.quality_grid = tk.Frame(box, bg=c['surface'])
        self.quality_grid.pack(fill=tk.X)
        self.quality_buttons = {}
        self.select_format("mp4")

        box = self.card(panel, "Save to")
        row = tk.Frame(box, bg=c['surface'])
        row.pack(fill=tk.X)
        self.output_entry = self.entry(row, self.output_path)
        self.output_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=9, padx=(0, 8))
        self.create_context_menu(self.output_entry)
        FlatButton(row, "Browse…", self.browse_folder, c['field'], c['text'], c['border'],
                   self.font(12), padx=14, pady=9).pack(side=tk.RIGHT)
        self.storage_label = tk.Label(box, text="", font=self.font(11), bg=c['surface'], fg=c['text2'])
        self.storage_label.pack(anchor=tk.W, pady=(8, 0))
        self.output_path.trace_add('write', lambda *args: self.update_storage_info())

        self.download_btn = FlatButton(panel, "Download", self.start_download, c['accent'], 'white',
                                       c['accent_hover'], self.font(14, 'bold'), pady=14)
        self.download_btn.pack(fill=tk.X, pady=(4, 0))
        return panel

    def create_right_panel(self, parent):
        c = self.colors
        panel = tk.Frame(parent, bg=c['bg'])

        box = self.card(panel, "Video info")
        self.info_text = self.text_area(box, height=7)
        self.info_text.config(state=tk.DISABLED)
        self.info_text.pack(fill=tk.X)

        box = self.card(panel, "Progress")
        self.progress = ttk.Progressbar(box, mode='determinate', maximum=100, value=0,
                                        style='Accent.Horizontal.TProgressbar')
        self.progress.pack(fill=tk.X, pady=(2, 8))
        self.status_label = tk.Label(box, text="Ready to download", font=self.font(12),
                                     bg=c['surface'], fg=c['text2'])
        self.status_label.pack(anchor=tk.W)

        box = self.card(panel, "Log", expand=True)
        wrap = tk.Frame(box, bg=c['field'])
        wrap.pack(fill=tk.BOTH, expand=True)
        self.log_text = self.text_area(wrap)
        scrollbar = ttk.Scrollbar(wrap, orient=tk.VERTICAL, command=self.log_text.yview,
                                  style='Dark.Vertical.TScrollbar')
        self.log_text.configure(yscrollcommand=scrollbar.set)
        self.create_context_menu(self.log_text)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        return panel

    def toggle_advanced(self):
        """Toggle advanced settings visibility"""
        # This will be implemented to show/hide advanced options
        pass
    
    def create_context_menu(self, widget):
        """Create right-click context menu for text widgets"""
        context_menu = tk.Menu(widget, tearoff=0, bg=self.colors['secondary'], 
                              fg=self.colors['text'], font=self.font(10))
        
        context_menu.add_command(label="📋 Paste", command=lambda: self.paste_text(widget))
        context_menu.add_command(label="✂️ Cut", command=lambda: self.cut_text(widget))
        context_menu.add_command(label="📄 Copy", command=lambda: self.copy_text(widget))
        context_menu.add_separator()
        context_menu.add_command(label="🗑️ Clear", command=lambda: self.clear_text(widget))
        context_menu.add_command(label="🔍 Select All", command=lambda: self.select_all_text(widget))
        
        def show_context_menu(event):
            try:
                context_menu.tk_popup(event.x_root, event.y_root)
            finally:
                context_menu.grab_release()
        
        widget.bind("<Button-3>", show_context_menu)  # Right-click
        widget.bind("<Control-v>", lambda e: self.paste_text(widget))  # Ctrl+V
        widget.bind("<Control-c>", lambda e: self.copy_text(widget))  # Ctrl+C
        widget.bind("<Control-x>", lambda e: self.cut_text(widget))  # Ctrl+X
        widget.bind("<Control-a>", lambda e: self.select_all_text(widget))  # Ctrl+A
    
    def paste_text(self, widget):
        """Paste text from clipboard"""
        try:
            widget.event_generate("<<Paste>>")
        except:
            pass
    
    def copy_text(self, widget):
        """Copy selected text to clipboard"""
        try:
            widget.event_generate("<<Copy>>")
        except:
            pass
    
    def cut_text(self, widget):
        """Cut selected text to clipboard"""
        try:
            widget.event_generate("<<Cut>>")
        except:
            pass
    
    def clear_text(self, widget):
        """Clear all text in widget"""
        if isinstance(widget, tk.Entry):
            widget.delete(0, tk.END)
        elif isinstance(widget, tk.Text):
            widget.delete(1.0, tk.END)
    
    def select_all_text(self, widget):
        """Select all text in widget"""
        if isinstance(widget, tk.Entry):
            widget.select_range(0, tk.END)
        elif isinstance(widget, tk.Text):
            widget.tag_add(tk.SEL, "1.0", tk.END)
    
    def create_tooltip(self, widget, text):
        """Create a tooltip for a widget"""
        def show_tooltip(event):
            tooltip = tk.Toplevel()
            tooltip.wm_overrideredirect(True)
            tooltip.wm_geometry(f"+{event.x_root+10}+{event.y_root+10}")
            
            label = tk.Label(tooltip, text=text, 
                           bg=self.colors['primary'], fg=self.colors['text'],
                           font=self.font(9), padx=8, pady=4,
                           relief='solid', bd=1)
            label.pack()
            
            widget.tooltip = tooltip
        
        def hide_tooltip(event):
            if hasattr(widget, 'tooltip'):
                widget.tooltip.destroy()
                del widget.tooltip
        
        widget.bind("<Enter>", show_tooltip)
        widget.bind("<Leave>", hide_tooltip)
    
    def create_quality_buttons(self):
        """Rebuild the quality choices for the current format"""
        for widget in self.quality_grid.winfo_children():
            widget.destroy()
        self.quality_buttons.clear()
        if self.format_var.get() == "mp3":
            self.quality_label.config(text="AUDIO QUALITY")
            options = [("320 kbps", "320k"), ("256 kbps", "256k"), ("192 kbps", "192k"),
                       ("128 kbps", "128k"), ("96 kbps", "96k"), ("64 kbps", "64k")]
        else:
            self.quality_label.config(text="VIDEO QUALITY  ·  1080P")
            options = [("60 fps", "1080p60"), ("30 fps", "1080p"), ("High", "1080p_high"),
                       ("Medium", "1080p_med"), ("Low", "1080p_low"), ("Auto", "1080p_auto")]
        for i, (label, value) in enumerate(options):
            button = self.choice_button(self.quality_grid, label, lambda v=value: self.select_quality(v))
            button.grid(row=i // 3, column=i % 3, sticky="ew", padx=3, pady=3)
            self.quality_grid.columnconfigure(i % 3, weight=1, uniform="q")
            self.quality_buttons[value] = button
        self.select_quality(options[0][1])

    def select_format(self, format_type):
        self.format_var.set(format_type)
        self.mark_selected(self.format_buttons, format_type)
        self.create_quality_buttons()

    def select_quality(self, quality):
        self.quality_var.set(quality)
        self.mark_selected(self.quality_buttons, quality)

    def show_help(self):
        """Show help dialog"""
        help_text = """
🎬 All Video Downloader - Help

📎 Video URL:
• Paste any video URL from YouTube, Vimeo, Facebook, etc.
• The app will automatically detect the video source

🎵 Output Format:
• MP4: Download video with audio (recommended)
• MP3: Download only audio track

📺 Video Quality:
• 4K Ultra HD: Best quality (2160p)
• 1440p QHD: High quality (1440p)
• 1080p FHD: Full HD quality (1080p)
• 1080p 60fps: Full HD with 60fps
• 720p HD: HD quality (720p)
• 480p SD: Standard quality (480p)

📁 Save Location:
• Choose where to save downloaded files
• Default: Downloads folder

🚀 Start Download:
• Click to begin downloading
• Progress will be shown in the right panel

Created by Mert Aydıngüneş
        """
        
        # Create help window
        help_window = tk.Toplevel(self.root)
        help_window.title("Help - All Video Downloader")
        help_window.geometry("500x600")
        help_window.configure(bg=self.colors['bg'])
        help_window.resizable(False, False)
        
        # Center the window
        help_window.transient(self.root)
        help_window.grab_set()
        
        # Help content
        help_frame = tk.Frame(help_window, bg=self.colors['secondary'])
        help_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)
        
        # Title
        title_label = tk.Label(help_frame, text="❓ Help", 
                              font=self.font(18, 'bold'), 
                              bg=self.colors['secondary'], fg=self.colors['text'])
        title_label.pack(pady=(0, 20))
        
        # Help text
        help_text_widget = tk.Text(help_frame, wrap=tk.WORD, 
                                  bg=self.colors['primary'], fg=self.colors['text'],
                                  font=self.font(10), bd=0, relief='flat',
                                  state=tk.DISABLED)
        help_text_widget.pack(fill=tk.BOTH, expand=True, pady=(0, 20))
        
        # Insert help text
        help_text_widget.config(state=tk.NORMAL)
        help_text_widget.insert(1.0, help_text)
        help_text_widget.config(state=tk.DISABLED)
        
        # Close button
        close_btn = FlatButton(help_frame, "Close", help_window.destroy, self.colors['accent'], 'white',
                               self.colors['accent_hover'], self.font(12, 'bold'), padx=30, pady=10)
        close_btn.pack()
        
    def browse_folder(self):
        folder = filedialog.askdirectory(initialdir=self.output_path.get())
        if folder:
            self.output_path.set(folder)
            self.save_config()  # Save the selected path
    
    def update_storage_info(self):
        """Show real free space of the output folder"""
        try:
            usage = shutil.disk_usage(self.output_path.get())
        except (OSError, ValueError):
            self.storage_label.config(text="")
            return
        self.storage_label.config(text=format_free_space(usage.free))

    def load_config(self):
        """Load saved configuration from file"""
        try:
            if os.path.exists(self.config_file):
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    if 'output_path' in config:
                        self.output_path.set(config['output_path'])
        except Exception as e:
            print(f"Error loading config: {e}")
    
    def save_config(self):
        """Save current configuration to file"""
        try:
            config = {
                'output_path': self.output_path.get()
            }
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"Error saving config: {e}")
    
    def run_on_ui(self, func, *args, **kwargs):
        """Schedule a widget update on the Tk main thread"""
        self.root.after(0, lambda: func(*args, **kwargs))

    def log_message(self, message):
        self.log_text.insert(tk.END, f"{message}\n")
        self.log_text.see(tk.END)
        self.root.update_idletasks()
    
    def start_download(self):
        if self.is_downloading:
            return
            
        url = self.url_var.get().strip()
        if not url:
            messagebox.showerror("Error", "Please enter a URL")
            return
            
        if not self.output_path.get():
            messagebox.showerror("Error", "Please select an output folder")
            return
            
        # Start download in a separate thread
        self.is_downloading = True
        self.download_btn.config(state="disabled")
        self.set_progress(None, "Downloading...")

        thread = threading.Thread(target=self.download_video)
        thread.daemon = True
        thread.start()
    
    def set_progress(self, percent, text):
        """Update progress bar and status label (main thread only)"""
        if percent is None:
            if str(self.progress.cget('mode')) != 'indeterminate':
                self.progress.config(mode='indeterminate')
                self.progress.start()
        else:
            if str(self.progress.cget('mode')) != 'determinate':
                self.progress.stop()
                self.progress.config(mode='determinate', maximum=100)
            self.progress['value'] = percent
        if text:
            self.status_label.config(text=text)

    def reset_progress(self):
        """Stop the progress bar and reset it to 0 (main thread only)"""
        self.progress.stop()
        self.progress.config(mode='determinate', maximum=100)
        self.progress['value'] = 0

    def progress_hook(self, d):
        """Progress callback for yt-dlp downloads (runs on worker thread)"""
        if d['status'] in ('downloading', 'finished'):
            percent, text = format_progress(d)
            self.run_on_ui(self.set_progress, percent, text)
        if d['status'] == 'downloading':
            if 'total_bytes' in d:
                percent = (d['downloaded_bytes'] / d['total_bytes']) * 100
                speed = d.get('speed', 0)
                if speed:
                    speed_mb = speed / (1024 * 1024)
                    self.run_on_ui(self.log_message, f"📥 Downloading: {percent:.1f}% - {speed_mb:.2f} MB/s")
                else:
                    self.run_on_ui(self.log_message, f"📥 Downloading: {percent:.1f}%")
            elif 'total_bytes_estimate' in d:
                percent = (d['downloaded_bytes'] / d['total_bytes_estimate']) * 100
                speed = d.get('speed', 0)
                if speed:
                    speed_mb = speed / (1024 * 1024)
                    self.run_on_ui(self.log_message, f"📥 Downloading: ~{percent:.1f}% - {speed_mb:.2f} MB/s")
                else:
                    self.run_on_ui(self.log_message, f"📥 Downloading: ~{percent:.1f}%")
        elif d['status'] == 'finished':
            self.run_on_ui(self.log_message, "✅ Download finished, processing...")

    def download_video(self):
        try:
            url = self.url_var.get().strip()
            output_format = self.format_var.get()
            quality = self.quality_var.get()
            output_dir = self.output_path.get()
            
            # Configure yt-dlp options for high quality with SSL fixes
            ydl_opts = {
                'outtmpl': os.path.join(output_dir, '%(title)s.%(ext)s'),
                'format': self.get_format_selector(output_format, quality),
                'writesubtitles': False,
                'writeautomaticsub': False,
                'extract_flat': False,
                'no_warnings': False,
                'ignoreerrors': False,
                'prefer_insecure': False,
                'geo_bypass': True,
                'geo_bypass_country': None,
                'geo_bypass_ip_block': None,
                'progress_hooks': [self.progress_hook],
                # SSL ve bağlantı düzeltmeleri
                'socket_timeout': 30,
                'retries': 3,
                'fragment_retries': 3,
                'http_chunk_size': 10485760,  # 10MB chunks
                'sleep_interval': 1,
                'max_sleep_interval': 5,
                # SSL sertifika düzeltmeleri
                'cacert': certifi.where(),
                'legacy_server_connect': False,
                # User agent ve headers
                'http_headers': {
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
                }
            }
            
            if output_format == "mp3":
                # For MP3, try to find existing MP3 files first, then convert if needed
                ffmpeg_available = self.ffmpeg_path is not None
                ydl_opts.update({
                    'format': 'bestaudio[ext=mp3]/bestaudio/best',
                    'postprocessors': [{
                        'key': 'FFmpegExtractAudio',
                        'preferredcodec': 'mp3',
                        'preferredquality': '320',
                    }] if ffmpeg_available else [],
                })
                
                if ffmpeg_available and self.ffmpeg_path != 'ffmpeg':
                    ydl_opts['ffmpeg_location'] = os.path.dirname(self.ffmpeg_path)
            else:
                # For video, get the best quality with FFmpeg if available
                ffmpeg_available = self.ffmpeg_path is not None
                ydl_opts.update({
                    'format': self.get_format_selector(output_format, quality),
                    'postprocessors': [{
                        'key': 'FFmpegVideoConvertor',
                        'preferedformat': 'mp4',
                    }] if ffmpeg_available else [],
                })
                
                if ffmpeg_available and self.ffmpeg_path != 'ffmpeg':
                    ydl_opts['ffmpeg_location'] = os.path.dirname(self.ffmpeg_path)
            
            # Retry mechanism for SSL and connection errors
            max_retries = 3
            retry_count = 0
            
            while retry_count < max_retries:
                try:
                    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                        # Get video info first
                        self.run_on_ui(self.log_message, "🔍 Getting video information...")
                        self.run_on_ui(self.status_label.config, text="Analyzing video data...")
                        
                        info = ydl.extract_info(url, download=False)
                        title = info.get('title', 'Unknown')
                        duration = info.get('duration', 0)
                        uploader = info.get('uploader', 'Unknown')
                        view_count = info.get('view_count', 0)
                        upload_date = info.get('upload_date', 'Unknown')
                        
                        # Display video info
                        self.run_on_ui(self.display_video_info, info)
                        
                        self.run_on_ui(self.log_message, f"📹 Title: {title}")
                        self.run_on_ui(self.log_message, f"👤 Uploader: {uploader}")
                        self.run_on_ui(self.log_message, f"⏱️ Duration: {duration // 60}:{duration % 60:02d}")
                        self.run_on_ui(self.log_message, f"👀 Views: {view_count:,}")
                        self.run_on_ui(self.log_message, f"📅 Upload Date: {upload_date}")
                        self.run_on_ui(self.log_message, f"🎯 Quality: {quality.upper()}")
                        
                        # Start download
                        self.run_on_ui(self.log_message, "🚀 Starting download...")
                        self.run_on_ui(self.status_label.config, text="Downloading...")
                        
                        ydl.download([url])
                        
                    self.run_on_ui(self.log_message, "✅ Download completed successfully!")
                    self.run_on_ui(self.status_label.config, text="Download completed!")
                    break  # Success, exit retry loop
                    
                except Exception as e:
                    error_str = str(e).lower()
                    retry_count += 1
                    
                    # Check for SSL or connection errors
                    if any(keyword in error_str for keyword in ['ssl', 'session', 'connection', 'timeout', 'network']):
                        if retry_count < max_retries:
                            self.run_on_ui(self.log_message, f"⚠️ Connection error (attempt {retry_count}/{max_retries}): {str(e)}")
                            self.run_on_ui(self.log_message, f"🔄 Retrying in {retry_count * 2} seconds...")
                            self.run_on_ui(self.status_label.config, text=f"Retrying... ({retry_count}/{max_retries})")
                            
                            # Wait before retry
                            time.sleep(retry_count * 2)
                            
                            # Update yt-dlp options for retry
                            ydl_opts['socket_timeout'] = 30 + (retry_count * 10)
                            ydl_opts['retries'] = 5 + retry_count
                            ydl_opts['sleep_interval'] = retry_count
                            
                            continue
                        else:
                            # Max retries reached
                            raise e
                    else:
                        # Non-retryable error
                        raise e
            
        except Exception as e:
            error_str = str(e).lower()
            
            # Detailed error messages based on error type
            if 'ssl' in error_str or 'session' in error_str:
                error_msg = f"❌ SSL Connection Error: {str(e)}\n\n🔧 Çözüm önerileri:\n• İnternet bağlantınızı kontrol edin\n• Antivirus/firewall ayarlarını kontrol edin\n• VPN kullanıyorsanız kapatmayı deneyin\n• Programı yönetici olarak çalıştırın"
            elif 'network' in error_str or 'connection' in error_str:
                error_msg = f"❌ Network Error: {str(e)}\n\n🔧 Çözüm önerileri:\n• İnternet bağlantınızı kontrol edin\n• Proxy ayarlarınızı kontrol edin\n• URL'nin doğru olduğundan emin olun"
            elif 'ffmpeg' in error_str:
                error_msg = f"❌ FFmpeg Error: {str(e)}\n\n🔧 Çözüm önerileri:\n• FFmpeg otomatik indirilecek\n• İnternet bağlantınızı kontrol edin\n• Antivirus programınızı geçici olarak kapatın"
            elif 'format' in error_str or 'quality' in error_str:
                error_msg = f"❌ Format Error: {str(e)}\n\n🔧 Çözüm önerileri:\n• Farklı bir kalite seçin\n• Farklı bir format deneyin\n• Video mevcut olmayabilir"
            else:
                error_msg = f"❌ Error: {str(e)}\n\n🔧 Genel çözüm önerileri:\n• Programı yeniden başlatın\n• URL'nin doğru olduğundan emin olun\n• İnternet bağlantınızı kontrol edin"
            
            self.run_on_ui(self.log_message, error_msg)
            self.run_on_ui(self.status_label.config, text="Download failed!")
            self.run_on_ui(messagebox.showerror, "Download Error", error_msg)
            
        finally:
            self.is_downloading = False
            self.run_on_ui(self.download_btn.config, state="normal")
            self.run_on_ui(self.reset_progress)
    
    def display_video_info(self, info):
        """Display modern video information in the preview panel"""
        self.info_text.config(state=tk.NORMAL)
        self.info_text.delete(1.0, tk.END)
        
        info_text = f"""📹 {info.get('title', 'Unknown')}
👤 {info.get('uploader', 'Unknown')}
⏱️ {info.get('duration', 0) // 60}:{info.get('duration', 0) % 60:02d}
👀 {info.get('view_count', 0):,} views
📅 {info.get('upload_date', 'Unknown')}
🌐 {info.get('webpage_url', 'Unknown')}

Available formats:
"""
        
        # Get available formats with modern styling
        formats = info.get('formats', [])
        for fmt in formats[:10]:  # Show first 10 formats
            if fmt.get('vcodec') != 'none' or fmt.get('acodec') != 'none':
                height = fmt.get('height', 'Unknown')
                fps = fmt.get('fps', 'Unknown')
                ext = fmt.get('ext', 'Unknown')
                filesize = fmt.get('filesize', 0)
                if filesize:
                    size_mb = filesize / (1024 * 1024)
                    size_str = f"{size_mb:.1f}MB"
                else:
                    size_str = "Unknown"
                
                info_text += f"• {height}p {fps}fps {ext} ({size_str})\n"
        
        self.info_text.insert(1.0, info_text)
        self.info_text.config(state=tk.DISABLED)
    
    def get_format_selector(self, output_format, quality):
        if output_format == "mp3":
            return "bestaudio/best"
        
        # 1920x1080 (Full HD) focused format selectors - With FFmpeg support
        if self.ffmpeg_path:
            # High quality with FFmpeg available
            quality_selectors = {
                "1080p60": "bestvideo[height=1080][fps<=60]+bestaudio[ext=m4a]/bestvideo[height=1080]+bestaudio/best[height=1080][fps<=60]/best[height=1080]/best",
                "1080p": "bestvideo[height=1080]+bestaudio[ext=m4a]/bestvideo[height=1080]+bestaudio/best[height=1080]/best",
                "1080p_high": "bestvideo[height=1080][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height=1080]+bestaudio/best[height=1080][ext=mp4]/best[height=1080]/best",
                "1080p_med": "bestvideo[height=1080][filesize<500M]+bestaudio[ext=m4a]/bestvideo[height=1080]+bestaudio/best[height=1080]/best",
                "1080p_low": "bestvideo[height=1080][filesize<200M]+bestaudio[ext=m4a]/bestvideo[height=1080]+bestaudio/best[height=1080]/best",
                "1080p_auto": "bestvideo[height=1080]+bestaudio/best[height=1080]/best"
            }
        else:
            # Fallback without FFmpeg
            quality_selectors = {
                "1080p60": "best[height=1080][fps<=60]/best[height=1080]/best",
                "1080p": "best[height=1080]/best",
                "1080p_high": "best[height=1080][ext=mp4]/best[height=1080]/best",
                "1080p_med": "best[height=1080][filesize<500M]/best[height=1080]/best",
                "1080p_low": "best[height=1080][filesize<200M]/best[height=1080]/best",
                "1080p_auto": "best[height=1080]/best"
            }
        
        return quality_selectors.get(quality, "best[height=1080]/best")
    
    def check_ffmpeg_background(self):
        """Background FFmpeg check with downloading"""
        try:
            # Check if FFmpeg is in PATH
            result = subprocess.run(['ffmpeg', '-version'], 
                                  capture_output=True, text=True, timeout=3)
            if result.returncode == 0:
                self.ffmpeg_path = 'ffmpeg'
                self.log_message("✅ FFmpeg bulundu ve hazır!")
                return True
        except:
            pass
        
        # Check if FFmpeg is in local directory
        local_ffmpeg = os.path.join(os.path.dirname(__file__), 'ffmpeg', 'ffmpeg.exe')
        if os.path.exists(local_ffmpeg):
            self.ffmpeg_path = local_ffmpeg
            self.log_message("✅ Yerel FFmpeg bulundu!")
            return True
        
        # FFmpeg not found, download it
        self.log_message("🔍 FFmpeg bulunamadı, otomatik indiriliyor...")
        self.download_ffmpeg_safe()
        return False
    
    def check_ffmpeg_simple(self):
        """Simple FFmpeg check without downloading"""
        try:
            # Check if FFmpeg is in PATH
            result = subprocess.run(['ffmpeg', '-version'], 
                                  capture_output=True, text=True, timeout=3)
            if result.returncode == 0:
                self.ffmpeg_path = 'ffmpeg'
                self.log_message("✅ FFmpeg bulundu ve hazır!")
                return True
        except:
            pass
        
        # Check if FFmpeg is in local directory
        local_ffmpeg = os.path.join(os.path.dirname(__file__), 'ffmpeg', 'ffmpeg.exe')
        if os.path.exists(local_ffmpeg):
            self.ffmpeg_path = local_ffmpeg
            self.log_message("✅ Yerel FFmpeg bulundu!")
            return True
        
        # FFmpeg not found, but continue without it
        self.ffmpeg_path = None
        self.log_message("⚠️ FFmpeg bulunamadı, düşük kalite ile devam ediliyor.")
        return False
    
    def check_ffmpeg(self):
        """Check if FFmpeg is available and download if needed"""
        try:
            # Check if FFmpeg is in PATH
            result = subprocess.run(['ffmpeg', '-version'], 
                                  capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                self.ffmpeg_path = 'ffmpeg'
                print("✅ FFmpeg bulundu ve hazır!")
                return True
        except:
            pass
        
        # Check if FFmpeg is in local directory
        local_ffmpeg = os.path.join(os.path.dirname(__file__), 'ffmpeg', 'ffmpeg.exe')
        if os.path.exists(local_ffmpeg):
            self.ffmpeg_path = local_ffmpeg
            print("✅ Yerel FFmpeg bulundu!")
            return True
        
        # FFmpeg not found, download it
        print("🔍 FFmpeg bulunamadı, otomatik indiriliyor...")
        self.download_ffmpeg()
        return False
    
    def download_ffmpeg_safe(self):
        """Safe FFmpeg download with progress bar"""
        try:
            # Create ffmpeg directory
            ffmpeg_dir = os.path.join(os.path.dirname(__file__), 'ffmpeg')
            os.makedirs(ffmpeg_dir, exist_ok=True)
            
            # Try to download FFmpeg from multiple sources
            ffmpeg_downloaded = False
            
            # Method 1: Try direct download from gyan.dev (most reliable)
            try:
                self.log_message("🔍 FFmpeg indiriliyor (Kaynak 1)...")
                ffmpeg_url = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
                self.download_ffmpeg_from_url(ffmpeg_url, ffmpeg_dir)
                ffmpeg_downloaded = True
                self.log_message("✅ FFmpeg başarıyla indirildi!")
            except Exception as e:
                self.log_message(f"⚠️ Kaynak 1 başarısız: {str(e)}")
            
            # Method 2: Try GitHub releases if first method failed
            if not ffmpeg_downloaded:
                try:
                    self.log_message("🔍 FFmpeg indiriliyor (Kaynak 2)...")
                    # Try to find latest release
                    import json
                    github_api_url = "https://api.github.com/repos/BtbN/FFmpeg-Builds/releases/latest"
                    api_req = urllib.request.Request(github_api_url)
                    api_req.add_header('User-Agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')
                    
                    with urllib.request.urlopen(api_req, timeout=10) as api_response:
                        release_data = json.loads(api_response.read().decode())
                        
                        # Find win64-gpl.zip asset
                        for asset in release_data.get('assets', []):
                            if 'win64-gpl.zip' in asset['name']:
                                ffmpeg_url = asset['browser_download_url']
                                self.download_ffmpeg_from_url(ffmpeg_url, ffmpeg_dir)
                                ffmpeg_downloaded = True
                                self.log_message("✅ FFmpeg başarıyla indirildi!")
                                break
                except Exception as e:
                    self.log_message(f"⚠️ Kaynak 2 başarısız: {str(e)}")
            
            if not ffmpeg_downloaded:
                raise Exception("Tüm FFmpeg indirme kaynakları başarısız oldu. Lütfen internet bağlantınızı kontrol edin.")
            
            self.ffmpeg_path = os.path.join(ffmpeg_dir, 'ffmpeg.exe')
            self.log_message("🎯 Artık maksimum kalitede video indirebilirsiniz!")
            
        except Exception as e:
            self.hide_ffmpeg_progress()
            self.log_message(f"❌ FFmpeg indirme hatası: {str(e)}")
            self.log_message("⚠️ FFmpeg olmadan da çalışır, ancak kalite düşük olabilir.")
            self.ffmpeg_path = None
    
    def download_ffmpeg_from_url(self, ffmpeg_url, ffmpeg_dir):
        """Download FFmpeg from specific URL"""
        self.log_message(f"📥 FFmpeg indiriliyor: {ffmpeg_url}")
        
        # Show progress bar
        self.show_ffmpeg_progress()
        
        # Download FFmpeg with progress
        zip_path = os.path.join(ffmpeg_dir, 'ffmpeg.zip')
        
        # Create request with timeout and SSL context
        req = urllib.request.Request(ffmpeg_url)
        req.add_header('User-Agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')
        
        # Create SSL context with proper certificates
        ssl_context = ssl.create_default_context(cafile=certifi.where())
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE
        
        with urllib.request.urlopen(req, timeout=60, context=ssl_context) as response:
            total_size = int(response.headers.get('Content-Length', 0))
            downloaded = 0
            
            with open(zip_path, 'wb') as f:
                while True:
                    chunk = response.read(8192)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    
                    if total_size > 0:
                        percent = (downloaded / total_size) * 100
                        self.update_ffmpeg_progress(percent, downloaded, total_size)
        
        self.hide_ffmpeg_progress()
        self.log_message("📦 FFmpeg çıkarılıyor...")
        
        # Extract FFmpeg
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(ffmpeg_dir)
        
        # Find ffmpeg.exe in extracted files
        for root, dirs, files in os.walk(ffmpeg_dir):
            if 'ffmpeg.exe' in files:
                ffmpeg_exe = os.path.join(root, 'ffmpeg.exe')
                # Move to ffmpeg directory
                shutil.move(ffmpeg_exe, os.path.join(ffmpeg_dir, 'ffmpeg.exe'))
                break
        
        # Clean up
        os.remove(zip_path)
        for root, dirs, files in os.walk(ffmpeg_dir):
            for dir_name in dirs:
                if dir_name != 'ffmpeg':
                    shutil.rmtree(os.path.join(root, dir_name), ignore_errors=True)
    
    def download_ffmpeg(self):
        """Download and extract FFmpeg automatically"""
        try:
            # Create ffmpeg directory
            ffmpeg_dir = os.path.join(os.path.dirname(__file__), 'ffmpeg')
            os.makedirs(ffmpeg_dir, exist_ok=True)
            
            # Try to download FFmpeg from multiple sources
            ffmpeg_downloaded = False
            
            # Method 1: Try direct download from gyan.dev (most reliable)
            try:
                if hasattr(self, 'log_text'):
                    self.log_message("🔍 FFmpeg indiriliyor (Kaynak 1)...")
                ffmpeg_url = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
                self.download_ffmpeg_from_url_simple(ffmpeg_url, ffmpeg_dir)
                ffmpeg_downloaded = True
                if hasattr(self, 'log_text'):
                    self.log_message("✅ FFmpeg başarıyla indirildi!")
            except Exception as e:
                if hasattr(self, 'log_text'):
                    self.log_message(f"⚠️ Kaynak 1 başarısız: {str(e)}")
            
            # Method 2: Try GitHub releases if first method failed
            if not ffmpeg_downloaded:
                try:
                    if hasattr(self, 'log_text'):
                        self.log_message("🔍 FFmpeg indiriliyor (Kaynak 2)...")
                    # Try to find latest release
                    import json
                    github_api_url = "https://api.github.com/repos/BtbN/FFmpeg-Builds/releases/latest"
                    api_req = urllib.request.Request(github_api_url)
                    api_req.add_header('User-Agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')
                    
                    with urllib.request.urlopen(api_req, timeout=10) as api_response:
                        release_data = json.loads(api_response.read().decode())
                        
                        # Find win64-gpl.zip asset
                        for asset in release_data.get('assets', []):
                            if 'win64-gpl.zip' in asset['name']:
                                ffmpeg_url = asset['browser_download_url']
                                self.download_ffmpeg_from_url_simple(ffmpeg_url, ffmpeg_dir)
                                ffmpeg_downloaded = True
                                if hasattr(self, 'log_text'):
                                    self.log_message("✅ FFmpeg başarıyla indirildi!")
                                break
                except Exception as e:
                    if hasattr(self, 'log_text'):
                        self.log_message(f"⚠️ Kaynak 2 başarısız: {str(e)}")
            
            if not ffmpeg_downloaded:
                raise Exception("Tüm FFmpeg indirme kaynakları başarısız oldu. Lütfen internet bağlantınızı kontrol edin.")
            
            self.ffmpeg_path = os.path.join(ffmpeg_dir, 'ffmpeg.exe')
            if hasattr(self, 'log_text'):
                self.log_message("🎯 Artık maksimum kalitede video indirebilirsiniz!")
            
        except Exception as e:
            if hasattr(self, 'log_text'):
                self.log_message(f"❌ FFmpeg indirme hatası: {str(e)}")
                self.log_message("⚠️ FFmpeg olmadan da çalışır, ancak kalite düşük olabilir.")
    
    def download_ffmpeg_from_url_simple(self, ffmpeg_url, ffmpeg_dir):
        """Download FFmpeg from specific URL (simple version)"""
        if hasattr(self, 'log_text'):
            self.log_message(f"📥 FFmpeg indiriliyor: {ffmpeg_url}")
        
        # Download FFmpeg with timeout
        zip_path = os.path.join(ffmpeg_dir, 'ffmpeg.zip')
        urllib.request.urlretrieve(ffmpeg_url, zip_path)
        
        if hasattr(self, 'log_text'):
            self.log_message("📦 FFmpeg çıkarılıyor...")
        
        # Extract FFmpeg
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(ffmpeg_dir)
        
        # Find ffmpeg.exe in extracted files
        for root, dirs, files in os.walk(ffmpeg_dir):
            if 'ffmpeg.exe' in files:
                ffmpeg_exe = os.path.join(root, 'ffmpeg.exe')
                # Move to ffmpeg directory
                shutil.move(ffmpeg_exe, os.path.join(ffmpeg_dir, 'ffmpeg.exe'))
                break
        
        # Clean up
        os.remove(zip_path)
        for root, dirs, files in os.walk(ffmpeg_dir):
            for dir_name in dirs:
                if dir_name != 'ffmpeg':
                    shutil.rmtree(os.path.join(root, dir_name), ignore_errors=True)
    
    def show_ffmpeg_progress(self):
        """Show FFmpeg download progress bar"""
        # Create progress window
        self.progress_window = tk.Toplevel(self.root)
        self.progress_window.title("FFmpeg İndiriliyor")
        self.progress_window.geometry("400x150")
        self.progress_window.resizable(False, False)
        self.progress_window.configure(bg=self.colors['bg'])
        
        # Center the window
        self.progress_window.transient(self.root)
        self.progress_window.grab_set()
        
        # Progress label
        self.progress_label = tk.Label(
            self.progress_window,
            text="📥 FFmpeg indiriliyor...",
            font=self.font(12, 'bold'),
            fg=self.colors['text'],
            bg=self.colors['bg']
        )
        self.progress_label.pack(pady=20)
        
        # Progress bar
        self.progress_bar = ttk.Progressbar(
            self.progress_window,
            mode='determinate',
            length=350,
            style='Custom.Horizontal.TProgressbar'
        )
        self.progress_bar.pack(pady=10)
        
        # Status label
        self.progress_status = tk.Label(
            self.progress_window,
            text="Hazırlanıyor...",
            font=self.font(10),
            fg=self.colors['text'],
            bg=self.colors['bg']
        )
        self.progress_status.pack(pady=5)
        
        # Configure progress bar style
        style = ttk.Style()
        style.configure('Custom.Horizontal.TProgressbar',
                       background=self.colors['accent'],
                       troughcolor=self.colors['secondary'],
                       borderwidth=0,
                       lightcolor=self.colors['accent'],
                       darkcolor=self.colors['accent'])
    
    def update_ffmpeg_progress(self, percent, downloaded, total_size):
        """Update FFmpeg download progress"""
        if hasattr(self, 'progress_bar'):
            self.progress_bar['value'] = percent
            
            # Format file sizes
            downloaded_mb = downloaded / (1024 * 1024)
            total_mb = total_size / (1024 * 1024)
            
            status_text = f"İndiriliyor: {downloaded_mb:.1f} MB / {total_mb:.1f} MB ({percent:.1f}%)"
            self.progress_status.config(text=status_text)
            self.progress_window.update()
    
    def hide_ffmpeg_progress(self):
        """Hide FFmpeg download progress bar"""
        if hasattr(self, 'progress_window'):
            self.progress_window.destroy()
    
    def get_ffmpeg_path(self):
        """Get FFmpeg executable path"""
        return self.ffmpeg_path
    

def main():
    root = tk.Tk()
    app = URLConverter(root)
    root.mainloop()

if __name__ == "__main__":
    main()
