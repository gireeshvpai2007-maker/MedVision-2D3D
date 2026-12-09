from io import BytesIO

from fastapi import UploadFile, File, HTTPException
from PIL import Image, UnidentifiedImageError
from fastapi import FastAPI

# Create our FastAPI application
app = FastAPI(
    title="MedVision API",
    description="Knee Landmark Detection Research API",
    version="1.0.0"
)


@app.get("/")
def home():
    return {
        "message": "Welcome to MedVision API",
        "status": "running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "project": "MedVision-2D3D"
    }


@app.post("/upload-image")
async def upload_image(file: UploadFile = File(...)):
    # 1. Read the uploaded image
    contents = await file.read()

    # 2. Check file size (maximum 10 MB)
    max_size = 10 * 1024 * 1024

    if len(contents) > max_size:
        raise HTTPException(
            status_code=413,
            detail="Image exceeds the 10 MB limit"
        )

    if not contents:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file is empty"
        )

    # 3. Validate that the contents are actually an image
    try:
        image = Image.open(BytesIO(contents))
        image.verify()

        # Reopen after verify() to access image properties
        image = Image.open(BytesIO(contents))

    except (UnidentifiedImageError, OSError):
        raise HTTPException(
            status_code=400,
            detail="Invalid image file"
        )

    # 4. Return image metadata
    return {
        "message": "Image uploaded and validated successfully",
        "filename": file.filename,
        "format": image.format,
        "width": image.width,
        "height": image.height,
        "content_type": file.content_type
    }
