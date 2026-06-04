import csv
from pathlib import Path
import logging
import os
import io
from flask import Flask, abort, url_for, redirect, render_template, request
from werkzeug.utils import secure_filename
import boto3
from botocore.client import Config

logger = logging.getLogger(__name__)

app = Flask(__name__)

APP_DIR = Path(__file__).resolve().parent
UPLOAD_DIRECTORY= APP_DIR / "uploads"
BUCKET_NAME = os.getenv("S3_BUCKET", "csv-files")
ALLOWED_EXTENSIONS = {".csv"}

s3_endpoint = os.getenv("S3_ENDPOINT")
s3 = boto3.client(
    "s3",
    endpoint_url=s3_endpoint if s3_endpoint else None,
    aws_access_key_id=os.getenv("S3_ACCESS_KEY", "minioadmin"),
    aws_secret_access_key=os.getenv("S3_SECRET_KEY"),
    config=Config(signature_version="s3v4"),
    region_name=os.getenv("AWS_REGION", "eu-west-1"),
)

# Only allow .csv files to be uploaded
def validate_csv(filename):
    return Path(filename).suffix.lower() in ALLOWED_EXTENSIONS

@app.get("/")
def index():
    resp = s3.list_objects_v2(
        Bucket=BUCKET_NAME,
        Prefix="files/",
    )

    csv_files = [
        item["Key"].replace("files/", "", 1)
        for item in resp.get("Contents", [])
    ]

    return render_template("index.html", files=csv_files)

@app.post("/upload")
def upload_file():
    uploaded_file = request.files.get("file")

    if not uploaded_file or not uploaded_file.filename:
        return "No file found. Please make sure to upload a file", 

    filename = secure_filename(uploaded_file.filename)

    if not validate_csv(filename):
        return "Wrong file type. Please upload a CSV file.", 400

    contents = uploaded_file.read()
    try:
        rows = list(csv.reader(io.StringIO(contents.decode("utf-8-sig"))))
    except UnicodeDecodeError:
        return "Couldnt read the file. Make sure files encoded in UTF-8", 400
    
    s3.put_object(Bucket=BUCKET_NAME, Key=f"files/{filename}", Body=contents, ContentType="text/csv")

    return render_template("file.html", filename=filename, rows=rows)

@app.get("/files/<filename>")
def show_file(filename):
    filename = secure_filename(filename)
    try:
        resp = s3.get_object(Bucket=BUCKET_NAME, Key=f"files/{filename}")
    except Exception as error:
        return str(error), 500

    contents = resp["Body"].read()
    rows = list(csv.reader(io.StringIO(contents.decode("utf-8-sig"))))

    return render_template("file.html", filename=filename,rows=rows)
   
@app.get("/healthz")
def health():
    return {"status": "running"}


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
    )
