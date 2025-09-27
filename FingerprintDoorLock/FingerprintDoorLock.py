
import time
import serial
import adafruit_fingerprint
import RPi.GPIO as GPIO
import tkinter as tk
import threading

# ----------------- Fingerprint Setup -----------------
uart = serial.Serial("/dev/ttyUSB0", baudrate=57600, timeout=1)
finger = adafruit_fingerprint.Adafruit_Fingerprint(uart)

# ----------------- GPIO Setup -----------------
GPIO.setmode(GPIO.BCM)
GPIO.setwarnings(False)

lock_pin = 17
button_pin = 27

GPIO.setup(lock_pin, GPIO.OUT)
GPIO.setup(button_pin, GPIO.IN, pull_up_down=GPIO.PUD_UP)

lock_state = False
last_unlock_id = None   # Track which fingerprint unlocked
GPIO.output(lock_pin, GPIO.LOW)  # Initially locked

# ----------------- Lock Control -----------------
def toggle_lock(by_id=None):
    """Toggle lock state. If by_id is given, enforce same-fingerprint rule."""
    global lock_state, last_unlock_id

    if not lock_state:  # Currently locked -> Unlock
        GPIO.output(lock_pin, GPIO.HIGH)
        lock_status_label.config(text=f"Status: Unlocked (ID {by_id})", fg="green")
        lock_state = True
        last_unlock_id = by_id
        print(f"Unlocked by fingerprint ID {by_id}")
    else:  # Currently unlocked -> Lock
        if by_id is not None and by_id != last_unlock_id and by_id != "Manual":
            print(f"Fingerprint ID {by_id} cannot lock (only ID {last_unlock_id} can)")
            return  # Ignore different fingerprint
        GPIO.output(lock_pin, GPIO.LOW)
        lock_status_label.config(text="Status: Locked", fg="red")
        lock_state = False
        print(f"Locked by fingerprint ID {by_id}")
        last_unlock_id = None

# ----------------- Fingerprint Scanner Thread -----------------
class FingerprintDoorLock(threading.Thread):
    """Thread for scanning fingerprints to control lock"""

    def __init__(self):
        super().__init__(daemon=True)
        self.running = True
        self.paused = False

    def run(self):
        while self.running:
            if self.paused:
                time.sleep(0.2)
                continue

            fid = self.get_fingerprint()
            if fid:
                root.after(0, toggle_lock, fid)
                time.sleep(2)  # Prevent double triggers

    def get_fingerprint(self):
        if finger.get_image() != adafruit_fingerprint.OK:
            return None
        if finger.image_2_tz(1) != adafruit_fingerprint.OK:
            return None
        if finger.finger_search() != adafruit_fingerprint.OK:
            return None
        return finger.finger_id

    def stop(self):
        self.running = False

    def pause(self):
        self.paused = True

    def resume(self):
        self.paused = False

# ----------------- Fingerprint Enrollment -----------------
def enroll_finger(location, msg_label):
    for fingerimg in range(1, 3):
        if fingerimg == 1:
            msg_label.config(text="Place finger on sensor...")
        else:
            msg_label.config(text="Place same finger again...")

        while True:
            i = finger.get_image()
            if i == adafruit_fingerprint.OK:
                break
            elif i == adafruit_fingerprint.NOFINGER:
                root.update()
                continue
            else:
                msg_label.config(text="Imaging error")
                return False

        i = finger.image_2_tz(fingerimg)
        if i != adafruit_fingerprint.OK:
            msg_label.config(text="Templating failed")
            return False

        if fingerimg == 1:
            msg_label.config(text="Remove finger")
            time.sleep(1)
            while i != adafruit_fingerprint.NOFINGER:
                i = finger.get_image()

    i = finger.create_model()
    if i != adafruit_fingerprint.OK:
        msg_label.config(text="Fingerprints did not match")
        return False

    i = finger.store_model(location)
    if i == adafruit_fingerprint.OK:
        msg_label.config(text=f"Fingerprint stored at ID {location}")
        return True
    else:
        msg_label.config(text="Failed to store fingerprint")
        return False

# ----------------- GUI: Enroll Window -----------------
def open_enroll_window():
    doorlock_thread.pause()  # Pause scanning while enrolling
    enroll_win = tk.Toplevel(root)
    enroll_win.title("Enroll Fingerprint")
    enroll_win.geometry("350x250")

    tk.Label(enroll_win, text="Enter Fingerprint ID (0-127):").pack(pady=5)
    id_entry = tk.Entry(enroll_win)
    id_entry.pack(pady=5)

    status_label = tk.Label(enroll_win, text="", fg="blue")
    status_label.pack(pady=10)

    def start_enroll():
        try:
            location = int(id_entry.get())
            if location < 0 or location > 127:
                status_label.config(text="Invalid ID")
                return
        except ValueError:
            status_label.config(text="Enter a number")
            return
        enroll_finger(location, status_label)

    def back_to_main():
        enroll_win.destroy()
        doorlock_thread.resume()  # Resume scanning after closing enrollment

    tk.Button(enroll_win, text="Start Enroll", command=start_enroll).pack(pady=10)
    tk.Button(enroll_win, text="Back to Main", command=back_to_main).pack(pady=5)

# ----------------- GUI: Main Door Lock -----------------
root = tk.Tk()
root.title("Fingerprint Door Lock")
root.geometry("350x300")

lock_status_label = tk.Label(root, text="Status: Locked", font=('Helvetica', 14), fg="red")
lock_status_label.pack(pady=20)

def manual_toggle():
    global lock_state, last_unlock_id
    if not lock_state:
        toggle_lock("Manual")
    else:
        toggle_lock(last_unlock_id or "Manual")

toggle_button = tk.Button(root, text="Manual Toggle", command=manual_toggle,
                          font=('Helvetica', 12), width=20)
toggle_button.pack(pady=10)

enroll_button = tk.Button(root, text="Enroll Fingerprint", command=open_enroll_window,
                          font=('Helvetica', 12), width=20)
enroll_button.pack(pady=10)

# ----------------- GPIO Button Input -----------------
def check_button_input():
    if GPIO.input(button_pin) == GPIO.LOW:
        manual_toggle()
    root.after(100, check_button_input)

root.after(100, check_button_input)

# ----------------- Start Fingerprint Thread -----------------
doorlock_thread = FingerprintDoorLock()
doorlock_thread.start()

# ----------------- Run Program -----------------
try:
    root.mainloop()
finally:
    GPIO.cleanup()
