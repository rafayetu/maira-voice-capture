"""
capture_audio.py

---
-------------
Record either:
  (1) Windows playback audio via WASAPI Loopback   — captures whatever Audacity plays, OR
  (2) Direct input device (e.g. your USB converter line-in)

It saves high‑quality WAV files and prints live loudness for feedback.
"""
import os
import sys
import logging
import threading
import tkinter as tk
import soundfile as sf
import sounddevice as sd

from src.call import Call
from src.base import Base




# ===============================
# INTERNAL SETUP
# ===============================

class AudioRecorder(Base):
    TEST_AUDIO_FILE = os.getenv("TEST_AUDIO_FILE")
 
    def __init__(self):
        self.call = None
        self.test_audio_thread = None
        self.recording_thread = None


    def find_loopback_device(self):
        """Locate the first WASAPI loopback input device automatically."""
        hostapis = sd.query_hostapis()
        wasapi_index = None
        for i, api in enumerate(hostapis):
            if "WASAPI" in api["name"]:
                wasapi_index = i
                break
        if wasapi_index is None:
            logging.error("❌ WASAPI not found. Requires Windows 10+.")
            sys.exit(1)
        for d in sd.query_devices():
            if d["hostapi"] == wasapi_index and "Loopback" in d["name"] and d["max_input_channels"] > 0:
                logging.info("✅ Using loopback device:", d["name"])
                return d["index"]
        logging.error("❌ No loopback device found. Enable 'Stereo Mix' or a virtual cable in sound settings.")
        sys.exit(1)

    def find_input_device(self, name_hint=None):
        """Optionally find an input by partial name match."""
        devices = sd.query_devices()
        if not name_hint:
            print("\nAvailable input devices:\n")
            for i, d in enumerate(devices):
                if d["max_input_channels"] > 0:
                    print(f"{i:2d}: {d['name']}")
            ind = int(input("\nEnter device index to use: "))
            return ind

        for i, d in enumerate(devices):
            if name_hint.lower() in d["name"].lower() and d["max_input_channels"] > 0:
                logging.info("✅ Using input device:", d["name"])
                return i
        logging.error(f"❌ Could not find device matching '{name_hint}'.")
        sys.exit(1)

    def start_call(self, device_index):
        # call = Call(device_index)
        # call.record()
        # call.finalize()
        """Start the call/recording in a background thread."""
        if self.recording_thread and self.recording_thread.is_alive():
            print("Recording already in progress.")
            return
        self.call = Call(device_index)
        self.recording_thread = threading.Thread(target=self._run_call, daemon=True)
        self.recording_thread.start()

    def _play_sample_audio(self):
        logging.info("🎵 Playing sample audio for testing...")

        sample_file = self.TEST_AUDIO_FILE
        if os.path.exists(sample_file):
            data, fs = sf.read(sample_file, dtype="float32")
            sd.play(data, fs)
            sd.wait()
        else:
            logging.warning(f"Sample audio file '{sample_file}' not found. Skipping playback.")

    def _run_call(self):
        """Internal method to run record and finalize."""
        if self.is_test_mode:
            self.test_audio_thread = threading.Thread(target=self._play_sample_audio, daemon=True)
            self.test_audio_thread.start()

        self.call.record()
        self.call.finalize()

    def stop_call(self):
        """Stop the ongoing call/recording."""
        if self.test_audio_thread and self.test_audio_thread.is_alive():
            logging.info("⏹️ Stopping test audio playback...")
            sd.stop()  # Interrupt any ongoing audio playback
            self.test_audio_thread.join(timeout=5)  # Wait up to 5s for thread to finish

        if self.call:
            logging.info("⏹️ Stopping call recording...")
            self.call.stop()
        
        if self.recording_thread:
            self.recording_thread.join(timeout=5)  # Wait up to 5s for thread to finish


