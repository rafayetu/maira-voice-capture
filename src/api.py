

import datetime
import logging
import os

import requests


class API(object):
    PROJECT_KEY = os.getenv("PROJECT_KEY")
    API_KEY = os.getenv("API_KEY")
    BASE_URL = os.getenv("BASE_URL")
    API_VERSION = "v1"
    LOG_FILE = "error_logs.txt"

    def __init__(self, call):
        self.call = call

    def build_header(self):
        return {
            "Content-Type": "application/json",
            "project-key": self.PROJECT_KEY,
            "api-key": self.API_KEY
        }
    
    @property
    def call_api_url(self):
        return f"{self.BASE_URL}/{self.API_VERSION}/call/create"

    @property
    def ask_api_url(self):
        return f"{self.BASE_URL}/{self.API_VERSION}/gpt/ask"

    def send_call_metadata(self):
        headers = self.build_header()

        try:
            response = requests.post(self.call_api_url, json=self.call.metadata, headers=headers)
            response.raise_for_status()
            # logging.info(f"Call metadata sent successfully to POST endpoint: {response.json()}")
        except requests.exceptions.RequestException as e:
            logging.error(f"❌ Failed to send call metadata: {e}")
            # log_error_message(f"Failed to send call metadata: {e}")
            self.log_error_message(f"Failed to send call metadata: {e}", "API Communication Error")

    def log_error_message(self, error_message, context="General Error"):
        """
        Logs error messages to a file with a timestamp and sends Slack notification.
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # Send to Slack first (non-blocking)
        # try:
        #     if not "Error code: 429" in error_message:
        #         send_slack_notification(error_message, context)
        # except Exception as slack_error:
        #     logging.warning(f"Failed to send Slack notification: {slack_error}")
        
        # Log to file
        with open(self.LOG_FILE, "a") as log_file:
            log_file.write(f"\n[{timestamp}] {context}:\n")
            log_file.write(error_message + "\n" + "="*60 + "\n")

