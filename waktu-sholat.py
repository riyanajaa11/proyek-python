import sys
import os
import time
import threading
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox

# optional imports
try:
    from tkcalendar import DateEntry
except Exception:
    DateEntry = None

try:
    import requests
except Exception:
    requests = None

try:
    import pygame
except Exception:
    pygame = None

# -------------------------
# Helper: resource path (for PyInstaller single-file)
# -------------------------
def resource_path(relative):
    """
    Return absolute path to resource, works for dev and for PyInstaller (--onefile).
    """
    try:
        base = sys._MEIPASS  # type: ignore
    except Exception:
        base = os.path.abspath(".")
    return os.path.join(base, relative)

# -------------------------
# Audio files (use resource_path)
# -------------------------
ADZAN_SOUND = resource_path("adzan.mp3")
IQAMAH_SOUND = resource_path("iqama.mp3")
GIF_FILE = resource_path("sholat.gif")

# -------------------------
# Initialize pygame (if available)
# -------------------------
if pygame:
    try:
        pygame.mixer.init()
    except Exception:
        pygame = None  # disable if init fails

# -------------------------
# Cities and label mapping
# -------------------------
cities = ["Jakarta", "Surabaya", "Bandung", "Medan", "Semarang", "Makassar",
    "Palembang", "Tangerang", "Depok", "Bekasi", "Malang", "Yogyakarta",
    "Denpasar", "Pontianak", "Banjarmasin", "Samarinda", "Pekanbaru",
    "Padang", "Balikpapan", "Manado", "Batam", "Mataram", "Ambon", "Jayapura",
    "Nganjuk"]

label_mapping = {
    'Fajr': '🕌 Subuh',
    'Dhuhr': '☀️ Dzuhur',
    'Asr': '🌤️ Ashar',
    'Maghrib': '🌇 Maghrib',
    'Isha': '🌙 Isya',
    'Imsak': '🔕 Imsak',
    'Sunrise': '🌅 Terbit'
}

# -------------------------
# Function: get prayer times (uses Aladhan API)
# -------------------------
def get_prayer_times(city, date=None):
    if requests is None:
        messagebox.showerror("Library missing", "Library 'requests' tidak terinstall.")
        return {}
    try:
        country = "Indonesia"
        if date:
            # API expects timestamp for timingsByCity with date in some endpoints
            timestamp = int(datetime.strptime(date, "%Y-%m-%d").timestamp())
            url = f"https://api.aladhan.com/v1/timingsByCity/{timestamp}?city={city}&country={country}&method=20"
        else:
            url = f"https://api.aladhan.com/v1/timingsByCity?city={city}&country={country}&method=20"
        res = requests.get(url, timeout=10).json()
        return res["data"]["timings"]
    except Exception as e:
        # Don't crash; return empty dict
        print("Error get_prayer_times:", e)
        return {}

# -------------------------
# Audio playback (threaded)
# -------------------------
def play_adzan():
    # start playback in a daemon thread to avoid blocking UI
    t = threading.Thread(target=_play_adzan_thread, daemon=True)
    t.start()

def _play_adzan_thread():
    if pygame is None:
        root.after(0, lambda: messagebox.showerror("Audio error", "Library 'pygame' tidak tersedia atau gagal inisialisasi."))
        return
    try:
        if not os.path.isfile(ADZAN_SOUND):
            raise FileNotFoundError("File adzan.mp3 tidak ditemukan.")
        pygame.mixer.music.load(ADZAN_SOUND)
        pygame.mixer.music.play()
        # visual effects must be scheduled in main thread
        root.after(0, flash_window)
        root.after(0, show_animation)
        # wait while music playing (non-blocking for UI)
        while pygame.mixer.music.get_busy():
            time.sleep(0.3)
        # play iqama if available
        if os.path.isfile(IQAMAH_SOUND):
            pygame.mixer.music.load(IQAMAH_SOUND)
            pygame.mixer.music.play()
    except Exception as e:
        root.after(0, lambda: messagebox.showerror("Gagal Memutar Suara", str(e)))

# -------------------------
# Flash window effect (non-blocking)
# -------------------------
def flash_window():
    sequence = ["red", "#1e1e2a"] * 6
    def step(i=0):
        if i < len(sequence):
            root.configure(bg=sequence[i])
            root.after(300, lambda: step(i+1))
        else:
            root.configure(bg="#1e1e2a")
    step(0)

# -------------------------
# Show animation GIF (non-blocking)
# -------------------------
def show_animation():
    if not os.path.isfile(GIF_FILE):
        return
    # create toplevel with image
    try:
        anim = tk.Toplevel(root)
        anim.title("Sholat")
        anim.configure(bg="black")
        # PhotoImage supports GIF; for animated GIF additional work needed.
        img = tk.PhotoImage(file=GIF_FILE)
        lbl = tk.Label(anim, image=img, bg="black")
        lbl.image = img
        lbl.pack()
        anim.after(10000, anim.destroy)
    except Exception:
        pass

# -------------------------
# Alarm checking loop (background)
# -------------------------
def check_adzan():
    notified = set()
    while True:
        now = datetime.now().strftime("%H:%M")
        today = datetime.now().strftime("%Y-%m-%d")
        try:
            if selected_date.get() == today:
                for name, time_str in prayer_times.items():
                    jam = time_str[:5]  # format "HH:MM"
                    if now == jam and alarm_enabled.get() and name not in notified:
                        play_adzan()
                        # show notification in main thread
                        root.after(0, lambda n=name: messagebox.showinfo("Waktu Sholat", f"Sudah masuk waktu {label_mapping.get(n, n)}"))
                        notified.add(name)
        except Exception as e:
            print("Error in check_adzan loop:", e)
        time.sleep(10)

# -------------------------
# Utility: get next prayer for countdown
# -------------------------
def get_next_prayer(now):
    today = now.date()
    for name in ['Fajr', 'Sunrise', 'Dhuhr', 'Asr', 'Maghrib', 'Isha']:
        try:
            waktu = datetime.strptime(prayer_times[name], "%H:%M").time()
            combined = datetime.combine(today, waktu)
            if combined > now:
                return name, combined
        except Exception:
            continue
    return None, None

# -------------------------
# Update clock + countdown (UI mainloop via after)
# -------------------------
def update_clock():
    now = datetime.now()
    clock_label.config(text=now.strftime("%H:%M:%S"))

    if selected_date.get() == now.strftime("%Y-%m-%d"):
        next_name, next_time = get_next_prayer(now)
        if next_name:
            diff = next_time - now
            h, m, s = diff.seconds // 3600, (diff.seconds % 3600) // 60, diff.seconds % 60
            countdown_label.config(text=f"{label_mapping[next_name]} dalam {h:02d}:{m:02d}:{s:02d}")
        else:
            countdown_label.config(text="Semua waktu sholat telah lewat.")
    else:
        countdown_label.config(text=f"Jadwal untuk {selected_date.get()}")

    root.after(1000, update_clock)

# -------------------------
# Display and refresh schedule
# -------------------------
def display_prayer_times():
    text = ""
    for name in ['Imsak', 'Fajr', 'Sunrise', 'Dhuhr', 'Asr', 'Maghrib', 'Isha']:
        t = prayer_times.get(name, "-")
        text += f"{label_mapping.get(name, name):<15}: {t}\n"
    prayer_label.config(text=text)

def refresh_schedule():
    global prayer_times
    city = city_var.get()
    date = selected_date.get()
    prayer_times = get_prayer_times(city, date)
    if prayer_times:
        display_prayer_times()
    else:
        messagebox.showerror("Error", "Gagal mengambil jadwal. Periksa koneksi internet.")

# -------------------------
# Toggle alarm label text
# -------------------------
def toggle_alarm():
    toggle_button.config(text="Matikan Alarm" if alarm_enabled.get() else "Nyalakan Alarm")

# -------------------------
# Tes adzan manual
# -------------------------
def tes_adzan():
    play_adzan()
    root.after(0, lambda: messagebox.showinfo("Tes Adzan", "Adzan sedang diputar."))

# -------------------------
# Build GUI
# -------------------------
root = tk.Tk()
root.title("🕌 Jadwal Sholat Indonesia")
root.geometry("460x650")
root.configure(bg="#1e1e2a")

font_big = ("Helvetica", 48)
font_normal = ("Helvetica", 13)

main_frame = tk.Frame(root, bg="#2d2f3a", bd=2, relief=tk.RIDGE)
main_frame.place(relx=0.5, rely=0.5, anchor='center', width=430, height=620)

tk.Label(main_frame, text="🕌 Jadwal Sholat Indonesia", font=("Helvetica", 16, "bold"), fg="#00ffff", bg="#2d2f3a").pack(pady=(15, 5))
tk.Label(main_frame, text="﷽", font=("Traditional Arabic", 24), fg="gold", bg="#2d2f3a").pack()

tk.Label(main_frame, text="🕒 Jam Digital", font=("Helvetica", 11), fg="white", bg="#2d2f3a").pack()
clock_label = tk.Label(main_frame, font=font_big, fg="#00ffcc", bg="#2d2f3a")
clock_label.pack()

countdown_label = tk.Label(main_frame, font=font_normal, fg="yellow", bg="#2d2f3a")
countdown_label.pack(pady=5)

tk.Label(main_frame, text="📍 Pilih Kota:", font=font_normal, fg="white", bg="#2d2f3a").pack()
city_var = tk.StringVar(value="Nganjuk")
city_dropdown = ttk.Combobox(main_frame, textvariable=city_var, values=cities, font=font_normal)
city_dropdown.pack(pady=5)

tk.Label(main_frame, text="📆 Pilih Tanggal:", font=font_normal, fg="white", bg="#2d2f3a").pack()
selected_date = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
if DateEntry:
    calendar = DateEntry(main_frame, date_pattern='yyyy-mm-dd', textvariable=selected_date, font=font_normal)
else:
    calendar = ttk.Entry(main_frame, textvariable=selected_date, font=font_normal)
calendar.pack(pady=5)

tk.Button(main_frame, text="🔄 Tampilkan Jadwal", font=font_normal, command=refresh_schedule).pack(pady=5)

prayer_label = tk.Label(main_frame, font=font_normal, fg="white", bg="#2d2f3a", justify="left")
prayer_label.pack(pady=10)

tk.Button(main_frame, text="🔊 Tes Suara Adzan", font=font_normal, command=tes_adzan).pack(pady=5)

alarm_enabled = tk.BooleanVar(value=True)
toggle_button = tk.Checkbutton(main_frame, text="Matikan Alarm", font=font_normal, fg="white", bg="#2d2f3a",
                               variable=alarm_enabled, onvalue=True, offvalue=False, command=toggle_alarm)
toggle_button.pack(pady=5)

# -------------------------
# Start: get schedule, start loops
# -------------------------
prayer_times = get_prayer_times(city_var.get(), selected_date.get()) or {}
display_prayer_times()
update_clock()

# start background thread to check adzan
t_check = threading.Thread(target=check_adzan, daemon=True)
t_check.start()

root.mainloop()
