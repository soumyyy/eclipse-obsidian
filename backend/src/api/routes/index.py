"""
Index management routes for Eclipse Backend

Handles FAISS index upload and extraction operations.
"""

import os
import zipfile
import shutil
from pathlib import Path
from typing import List
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File

from ...core.auth import require_api_key
from ...core.config import settings

router = APIRouter(prefix="", tags=["index"])


@router.post("/api/upload-index")
async def upload_faiss_index(
    files: List[UploadFile] = File(...),
    api_key: str = Depends(require_api_key)
):
    """Upload FAISS index files to the server."""
    try:
        # Ensure data directory exists (align with FAISS repo expectation)
        data_dir = str(settings.data_dir)
        os.makedirs(data_dir, exist_ok=True)

        uploaded_files = []
        for f in files:
            try:
                raw = await f.read()
                filename = f.filename or "unknown"

                # Save the file to the data directory
                file_path = os.path.join(data_dir, filename)
                with open(file_path, "wb") as file:
                    file.write(raw)

                uploaded_files.append(filename)
                print(f"Successfully uploaded: {filename} to {file_path}")

            except Exception as e:
                print(f"Error uploading {f.filename}: {e}")
                continue

        if not uploaded_files:
            return {"ok": False, "error": "No files were uploaded successfully"}

        return {
            "ok": True,
            "uploaded": uploaded_files,
            "message": f"Successfully uploaded {len(uploaded_files)} files to {data_dir}"
        }

    except Exception as e:
        print(f"Error in upload_faiss_index: {e}")
        raise HTTPException(status_code=500, detail=f"Index upload failed: {str(e)}")


@router.post("/api/extract-index")
async def extract_faiss_index(api_key: str = Depends(require_api_key)):
    """Extract the uploaded data.zip file to /app/data/."""
    try:
        data_dir = str(settings.data_dir)
        zip_path = os.path.join(data_dir, "data.zip")

        if not os.path.exists(zip_path):
            raise HTTPException(
                status_code=404,
                detail="data.zip not found. Upload it first using /api/upload-index"
            )

        # Extract the ZIP file
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(data_dir)

        # List extracted files
        extracted_files = []
        for root, dirs, files in os.walk(data_dir):
            for file in files:
                if file != "data.zip":  # Skip the zip file itself
                    extracted_files.append(os.path.relpath(os.path.join(root, file), data_dir))

        # Remove the zip file to save space
        os.remove(zip_path)

        return {
            "ok": True,
            "extracted": extracted_files,
            "message": f"Successfully extracted {len(extracted_files)} files from data.zip"
        }

    except Exception as e:
        print(f"Error extracting index: {e}")
        raise HTTPException(status_code=500, detail=f"Extraction failed: {str(e)}")
