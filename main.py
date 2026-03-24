import os
import logging

from dotenv import load_dotenv
import tkinter as tk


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
        

        ar = AudioRecorder()

        # Simple GUI with Tkinter
        root = tk.Tk()
        root.title("Maira Voice Analog Device Recorder")

        device_index = self.recorder.find_input_device()

        # Buttons
        start_button = tk.Button(root, text="Start Call", command=lambda: self.recorder.start_call(device_index))
        start_button.pack()

        stop_button = tk.Button(root, text="Stop Call", command=self.recorder.stop_call)
        stop_button.pack()

        root.mainloop()  # Run GUI event loop


if __name__ == "__main__":
    main = Main()
    main.start()