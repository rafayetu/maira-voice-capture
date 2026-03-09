import os
import boto3
import logging
from dotenv import load_dotenv
from botocore.exceptions import ClientError

load_dotenv()

class S3Bucket(object):
    AWS_ACCESS_KEY = os.getenv("AWS_ACCESS_KEY")
    AWS_SECRET_KEY = os.getenv("AWS_SECRET_KEY")
    AWS_REGION = os.getenv("AWS_REGION")
    ACCOUNT_ID = os.getenv("ACCOUNT_ID")
    PROJECT_ID = os.getenv("PROJECT_ID")
    BUCKET_NAME = os.getenv("BUCKET_NAME")
    TEMP_DIR = os.getenv("AUDIO_TEMP_DIR")

    UPLOAD_PATH = "contents/{account_id}/projects/{project_id}/stream/{session_id}/{session_id}_final_{file_name}"
    SESSION_ID = "test_session"
    

    def __init__(self):
        self.session = boto3.Session(
            aws_access_key_id=self.AWS_ACCESS_KEY,
            aws_secret_access_key=self.AWS_SECRET_KEY,
            region_name=self.AWS_REGION
        )
        self.client = self.session.client("s3")
    
    def get_signed_url(self, file_path):
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.BUCKET_NAME, "Key": file_path},
            ExpiresIn=604800
        )

    def get_bucket_file_path(self, file_name):
        return self.UPLOAD_PATH.format(
            account_id=self.ACCOUNT_ID,
            project_id=self.PROJECT_ID,
            session_id=self.SESSION_ID,
            file_name=file_name
        )


    def upload_audio_file(self, file_name):
        """
        Upload the wav file created to the S3 bucket
        """
        bucket_path = self.get_bucket_file_path(file_name)
        file_path = f"{self.TEMP_DIR}/{file_name}"

        try:
            self.client.upload_file(file_path, self.BUCKET_NAME, bucket_path)
            logging.info(f"✅ Uploaded '{file_name}' to S3 bucket at '{bucket_path}'")

            signed_url = self.get_signed_url(bucket_path)
            if signed_url:
                logging.info(f"🔗 Signed URL generated: {signed_url}")
                os.remove(file_path)
                return bucket_path, signed_url
            else:
                logging.error(f"File {bucket_path} does not exist in the bucket after upload.")
                return None, None

        except Exception as e:
            logging.error(f"Failed to upload file to S3: {e}")
