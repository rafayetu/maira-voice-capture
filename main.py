import os
import logging

from dotenv import load_dotenv

logging.basicConfig(
    level=logging.INFO,
    format='\r%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

load_dotenv()

from src.capture_audio import AudioRecorder

class Main(object):
    def __init__(self):
        self.recorder = AudioRecorder()
        

    def start(self):
        device_index = self.recorder.find_input_device()
        self.recorder.start_capture(device_index)


if __name__ == "__main__":
    main = Main()
    main.start()