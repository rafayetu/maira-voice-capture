# Standard library imports
import logging
import os
import time
from datetime import datetime
from concurrent.futures import TimeoutError as FutureTimeoutError

# Third party imports
import requests
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type


CHORUS_API_BASE_URL = os.getenv("CHORUS_BASE_URL")
PROJECT_KEY = os.getenv("PROJECT_KEY")
API_KEY = os.getenv("API_KEY")
BASE_URL = os.getenv("BASE_URL")
API_VERSION = "v1"

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

# Constants - exported so they can be imported by other modules
CHORUS_MAX_CONCURRENT = 4
CHORUS_REQUEST_TIMEOUT = 30  # Timeout for initial POST request
CHORUS_STATUS_TIMEOUT = 1800  # Maximum time to wait for completion (30 minutes)
CHORUS_RESULT_TIMEOUT = 1800  # 30 minutes - max time caller will wait for result

def build_header():
    """Build request headers for Chorus API"""
    return {
        "project-key": PROJECT_KEY,
        "api-key": API_KEY
    }

def log_error_message(error_message, context="General Error"):
    """
    Logs error messages to a file with a timestamp.
    Simplified version for testing (without Slack notifications).
    """
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_file = "error_logs.txt"
    with open(log_file, "a") as f:
        f.write(f"\n[{timestamp}] {context}:\n")
        f.write(error_message + "\n" + "="*60 + "\n")

def extract_filename_from_s3_url(s3_url):
    """Extract the filename from S3 presigned URL"""
    try:
        from urllib.parse import urlparse, unquote
        parsed_url = urlparse(s3_url)
        # Get the path and extract filename
        path = unquote(parsed_url.path)
        filename = os.path.basename(path)
        return filename
    except Exception as e:
        logging.error(f"Failed to extract filename from S3 URL: {e}")
        return None


class ChorusRequestManager:
    """
    Simplified Chorus API request manager for synchronous processing.
    Thread pool management is handled by the caller (diarization_executor in audio_transcription script).
    """
    
    def __init__(self):
        """Initialize the manager"""
        logging.info("Chorus Request Manager initialized (synchronous mode)")

    def process_sync(self, audio_path, language="ja", num_speakers=2, initial_prompt=None, is_url=False, session_id=None, update_callback=None):
        """
        Process a diarization request synchronously (blocks until complete).
        This method is called from diarization_executor worker threads.
        Includes automatic retry with exponential backoff for transient failures.
        
        Args:
            audio_path: Either file path or S3 presigned URL
            language: Target language for transcription
            num_speakers: Number of speakers to detect
            initial_prompt: Optional initial prompt for the API
            is_url: Boolean indicating if audio_path is a S3 URL
            session_id: Optional session ID for early metadata updates
            update_callback: Optional function(call_data, session_id) for metadata updates
            
        Returns:
            dict: Dictionary with raw_transcript and diarized_text
            
        Raises:
            Exception: If all retries fail (including fallback)
        """
        return self._process_with_retry(audio_path, language, num_speakers, initial_prompt, is_url, session_id, update_callback)
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((requests.RequestException, FutureTimeoutError)),
        reraise=True
    )
    def _process_with_retry(self, audio_path, language, num_speakers, initial_prompt, is_url, session_id, update_callback):
        """
        Worker function with automatic retry for transient failures.
        Called synchronously from diarization_executor workers.
        """
        try:
            # 1. Submit to Chorus API
            logging.info(f"Processing request for {audio_path[:50]}...")
            task_id = self._submit_to_chorus(audio_path, language, num_speakers, initial_prompt, is_url)
            
            # 2. Poll for result (with session_id and callback for early metadata updates)
            result = self._poll_chorus_status(task_id, session_id, update_callback)
            logging.info(f"Chorus API completed successfully for task {task_id}")
            return result
            
        except Exception as e:
            logging.error(f"Chorus API failed: {e}")
            raise  # Re-raise to let caller handle fallback if needed

    def _submit_to_chorus(self, audio_path, language, num_speakers, initial_prompt, is_url):
        """Submit request to Chorus API and return task_id"""
        request_data = {
            'task_type': 'diarization',
            'language': str(language),
            'num_speakers': str(num_speakers)
        }
        
        if initial_prompt:
            request_data['initial_prompt'] = initial_prompt

        # For both cases Make the requests in try except block
        
        if is_url:
            # For S3 URLs, use the audio_url field
            request_data['audio_url'] = audio_path
            response = requests.post(
                f"{CHORUS_API_BASE_URL}/speeches",
                data=request_data,
                headers=build_header(),
                timeout=CHORUS_REQUEST_TIMEOUT
            )
        else:
            # For file paths, use multipart/form-data
            with open(audio_path, 'rb') as audio:
                files = {
                    'file': (os.path.basename(audio_path), audio, 'audio/wav')
                }
                response = requests.post(
                    f"{CHORUS_API_BASE_URL}/speeches",
                    files=files,
                    data=request_data,
                    headers=build_header(),
                    timeout=CHORUS_REQUEST_TIMEOUT
                )

        try:
            response.raise_for_status()
            task_id = response.json()['task_id']
            logging.info(f"Chorus task created: {task_id}")
            return task_id
        except requests.RequestException as e:
            logging.error(f"Failed to submit to Chorus API: {e}")
            log_error_message(f"Failed to submit to Chorus API: {e}", "Chorus Submission Error")
            raise

    def _poll_chorus_status(self, task_id, session_id=None, update_callback=None):
        """Poll Chorus API for result until completion or timeout"""
        start_time = time.time()
        poll_interval = 60  # seconds
        raw_transcript_updated = False  # Track if we already updated raw transcript
        
        while True:
            # Check overall timeout
            if time.time() - start_time > CHORUS_STATUS_TIMEOUT:
                raise FutureTimeoutError(f"Chorus API polling timeout after {CHORUS_STATUS_TIMEOUT} seconds")

            # Poll status
            try:
                status_response = requests.get(
                    f"{CHORUS_API_BASE_URL}/speeches/{task_id}",
                    headers=build_header(),
                    timeout=10
                )
                status_response.raise_for_status()
                result = status_response.json()
            except requests.RequestException as e:
                logging.warning(f"Failed to poll status for task {task_id}: {e}")
                time.sleep(poll_interval)
                continue
            
            # Check if raw transcript is ready (only during processing, not queued)
            if not raw_transcript_updated and session_id and update_callback and result['status'] == 'processing':
                try:
                    # Safely navigate nested dictionary structure
                    raw_text = result.get('results', {}).get('transcription', {}).get('text')
                    if raw_text:
                        # Call the callback function (which has production's lock)
                        update_callback({
                            "audio_text": raw_text,
                            "use_dictionary": True
                        }, session_id)
                        logging.info(f"[📝] Raw transcript ready for {session_id}, metadata updated early")
                        raw_transcript_updated = True
                except Exception as e:
                    logging.warning(f"Failed to update raw transcript early for {session_id}: {e}")
            
            if result['status'] == 'completed':
                # Extract both transcripts
                raw_transcript = result['results']['transcription']['text']
                diarized_text = result['results']['diarization']['text']
                logging.info(f"Diarization completed for task {task_id}")
                return {
                    "raw_transcript": raw_transcript,
                    "diarized_text": diarized_text,
                    "raw_available_early": raw_transcript_updated
                }
                
            elif result['status'] == 'failed':
                error_msg = result.get('error', 'Unknown error')
                raise Exception(f"Chorus task failed: {error_msg}")
            
            # Still processing, wait before next poll
            time.sleep(poll_interval)
