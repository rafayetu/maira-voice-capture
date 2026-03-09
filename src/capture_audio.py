"""
capture_audio.py

---
-------------
Record either:
  (1) Windows playback audio via WASAPI Loopback   — captures whatever Audacity plays, OR
  (2) Direct input device (e.g. your USB converter line-in)

It saves high‑quality WAV files and prints live loudness for feedback.
"""

import logging

import sounddevice as sd
import soundfile as sf
import numpy as np
import queue
import datetime
import sys
import os
from src.audio_processor import AudioProcessor
from src.s3_bucket import S3Bucket

# ===============================
# CONFIGURATION
# ===============================

MODE = "input"       # choose: "loopback"  or  "input"
DURATION = 10           # seconds to record (None = until Ctrl+C)
SAMPLERATE = 44100      # 48000 or 44100 are safe choices
CHANNELS = 1            # converter/loopback usually mono
TEMP_DIR = os.getenv("AUDIO_TEMP_DIR")
FILE_NAME = "capture_{mode}_{timestamp:%Y%m%d_%H%M%S}.wav"

# ===============================
# INTERNAL SETUP
# ===============================

q = queue.Queue()

class Call(object):
    session_id = "test_session"

    def __init__(self, device_index):
        self.device_index = device_index
        self.file_name = None
        self.s3 = S3Bucket(self)
        self.processor = AudioProcessor(self)

    def audio_callback(self, indata, frames, t, status):
        if status:
            print("Status:", status)
        q.put(indata.copy())
        # Live feedback
        volume = np.linalg.norm(indata) / np.sqrt(len(indata))
        print(f"\r🎧 Loudness: {volume:.5f}", end="", flush=True)

    def get_file_name(self):
        return FILE_NAME.format(
            mode=MODE,
            timestamp=datetime.datetime.now()
        )
    
    @property
    def file_path(self):
        if not self.file_name:
            raise ValueError("File name not set. Call record() first.")
        return os.path.join(TEMP_DIR, self.file_name)
    
    def update_call_metadata(self, metadata):
        pass

    def record(self):
        frames = []
        print(f"\n🎧 Starting {MODE} capture... Press Ctrl+C to stop early.\n")

        with sd.InputStream(
            samplerate=SAMPLERATE,
            channels=CHANNELS,
            dtype="float32",
            callback=self.audio_callback,
            device=self.device_index,
            blocksize=2048,
        ):
            try:
                if DURATION is None:
                    while True:
                        frames.append(q.get())
                else:
                    for _ in range(int(DURATION * SAMPLERATE / 2048)):
                        frames.append(q.get())
            except KeyboardInterrupt:
                print("⏹️ Stopped by user.")

        # Write out recorded audio
        data = np.concatenate(frames, axis=0)
        
        self.file_name = self.get_file_name()

        sf.write(self.file_path, data, SAMPLERATE)
        logging.info(f"✅ Saved {len(data)/SAMPLERATE:.2f}s to '{self.file_name}'")
        return self.file_name

    def finalize(self):
        bucket_path, signed_url = self.s3.upload_audio_file()
        self.processor.diarize_audio(signed_url)




class AudioRecorder(object):

    def __init__(self):
        pass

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

    def start_capture(self, device_index):
        call = Call(device_index)
        call.record()
        call.finalize()
        


class APIConnection(object):
    def __init__(self):
        pass

def main():
    ar = AudioRecorder()

    if MODE == "loopback":
        device_index = ar.find_loopback_device()
    elif MODE == "input":
        # Provide name if you already know it, e.g., "USB Audio Device"
        device_index = ar.find_input_device(name_hint=None)
    else:
        print("MODE must be 'loopback' or 'input'.")
        sys.exit(1)

    ar.capture_audio(device_index)



if __name__ == "__main__":
    main()
