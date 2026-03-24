import os
import time
import queue
import logging
import threading
import numpy as np
import soundfile as sf
import sounddevice as sd
from datetime import datetime


from src.api import API
from src.base import Base
from src.s3_bucket import S3Bucket
from src.audio_processor import AudioProcessor

# ===============================
# CONFIGURATION
# ===============================

MODE = "input"       # choose: "loopback"  or  "input"
DURATION = 10        # seconds to record (None = until Ctrl+C)
SAMPLERATE = 44100   # 48000 or 44100 are safe choices
CHANNELS = 1         # converter/loopback usually mono
TEMP_DIR = os.getenv("AUDIO_TEMP_DIR")
FILE_NAME = "capture_{mode}_{timestamp:%Y%m%d_%H%M%S}.wav"

class Call(Base):
    def __init__(self, device_index):
        self.session_id = str(time.time())
        self.device_index = device_index
        self.file_name = None
        self.q = queue.Queue()

        self.s3 = S3Bucket(self)
        self.processor = AudioProcessor(self)
        self.api = API(self)

        self.metadata = dict(
            session_id=self.session_id,
            src_ip_address="src_ip",
            src_port=str("src_port"),
            dest_ip_address="dst_ip",
            dest_port=str("dst_port"),
            call_status="on_going",
            conversation_id=[],
            start_time=datetime.now().isoformat(),
            ssrc=str("ssrc"),
            dest_phone_name="dst_phone",
            dest_model_name="dst_model",
            dest_sip_address="dst_sip",
            dest_department="dst_dept",
        )
        
        self.stop_event = threading.Event()  # Event to signal stop
        self.stream = None  # Reference to the audio stream


    def audio_callback(self, indata, frames, t, status):
        if status:
            print("Status:", status)
        self.q.put(indata.copy())
        # Live feedback
        volume = np.linalg.norm(indata) / np.sqrt(len(indata))
        print(f"\r🎧 Loudness: {volume:.5f}", end="", flush=True)

    def get_file_name(self):
        return FILE_NAME.format(
            mode=MODE,
            timestamp=datetime.now()
        )
    
    @property
    def file_path(self):
        if not self.file_name:
            raise ValueError("File name not set. Call record() first.")
        return os.path.join(TEMP_DIR, self.file_name)
    
    def update_call_metadata(self, metadata):
        pass

    def record(self):
        logging.info(f"🎬 Starting new call recording with session ID: {self.session_id}")

        frames = []
        print(f"\n🎧 Starting {MODE} capture... Use button to stop.\n")

        with sd.InputStream(
            samplerate=SAMPLERATE,
            channels=CHANNELS,
            dtype="float32",
            callback=self.audio_callback,
            device=self.device_index,
            blocksize=2048,
        ) as self.stream:  # Store stream reference
            try:
                while not self.stop_event.is_set():  # Check for stop signal
                    frames.append(self.q.get(timeout=1))
            except queue.Empty:
                pass  # Timeout reached, continue checking stop_event
            except KeyboardInterrupt:
                print("⏹️ Stopped by user.")

        # Write out recorded audio
        if frames:  # Only save if we have data
            data = np.concatenate(frames, axis=0)
            self.file_name = self.get_file_name()
            sf.write(self.file_path, data, SAMPLERATE)
            logging.info(f"✅ Saved {len(data)/SAMPLERATE:.2f}s to '{self.file_name}'")
        return self.file_name

    def stop(self):
        """Signal the recording to stop."""
        self.stop_event.set()
        if self.stream:
            self.stream.stop()  # Immediately stop the audio stream
            self.stream.close()


    def finalize(self):
        bucket_path, signed_url = self.s3.upload_audio_file()
        self.processor.diarize_audio(signed_url)