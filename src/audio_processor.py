

import json
import logging

from src.base import Base
from src.chorus_request_manager import ChorusRequestManager


class AudioProcessor(Base):
    def __init__(self, call: "capture_audio.Call"):
        self.call = call
        self.chorus = ChorusRequestManager()

    def diarize_audio(self, audio_path):
        # Placeholder for diarization logic using Chorus API
        if self.is_test_env:
            audio_path = ".tmp/test_conversation.wav"

        result_dict = self.chorus.process_sync(
            audio_path=audio_path,
            language="ja",
            num_speakers=2,
            initial_prompt=None,
            is_url=False,
            session_id=self.call.session_id,
            update_callback=self.call.update_call_metadata
        )
        logging.info("🗣️ Diarization result: %s", result_dict)

