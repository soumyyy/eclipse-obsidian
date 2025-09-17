"""
Audio processing routes for Eclipse Backend

Handles audio transcription and processing.
"""

import os
import tempfile
from fastapi import APIRouter, HTTPException, UploadFile, File
from ...core.config import settings

router = APIRouter(prefix="", tags=["audio"])


@router.post("/api/transcribe")
async def transcribe_audio(audio: UploadFile = File(...)):
    """Transcribe audio using Whisper AI."""
    try:
        # Check if OpenAI API key is available (prefer settings, fallback to env)
        openai_api_key = settings.llm.openai_api_key or os.getenv("OPENAI_API_KEY")
        if not openai_api_key or not str(openai_api_key).strip():
            raise HTTPException(status_code=500, detail="OpenAI API key not configured")

        # Read the audio file
        audio_data = await audio.read()

        # Call OpenAI Whisper API
        import openai
        client = openai.OpenAI(api_key=openai_api_key)

        # Create a temporary file for the audio
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as temp_file:
            temp_file.write(audio_data)
            temp_file_path = temp_file.name

        try:
            with open(temp_file_path, "rb") as audio_file:
                transcript = client.audio.transcriptions.create(
                    model="whisper-1",
                    file=audio_file,
                    language="en"  # English only as requested
                )

            # Clean up temporary file
            os.unlink(temp_file_path)

            return {"ok": True, "text": transcript.text}
        except Exception as e:
            # Clean up temporary file on error
            if os.path.exists(temp_file_path):
                os.unlink(temp_file_path)
            raise e

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Transcription failed: {str(e)}")
