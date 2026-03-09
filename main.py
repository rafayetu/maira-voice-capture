import os
import logging

from dotenv import load_dotenv

logging.basicConfig(
    level=logging.INFO,
    format='\r%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

load_dotenv()

from capture_audio import AudioRecorder
from s3_bucket import S3Bucket

class Main(object):
    def __init__(self):
        self.s3 = S3Bucket()
        self.recorder = AudioRecorder()

    def start(self):
        device_index = self.recorder.find_input_device()
        file_name = self.recorder.capture_audio(device_index)
        bucket_path, signed_url = self.s3.upload_audio_file(file_name)



if __name__ == "__main__":
    main = Main()
    main.start()