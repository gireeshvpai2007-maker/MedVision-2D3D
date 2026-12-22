from pydantic import BaseModel, Field, StrictFloat, StrictInt
from io import BytesIO
from fastapi import UploadFile, File, HTTPException
from PIL import Image, UnidentifiedImageError
from fastapi import FastAPI
from backend.registry import router as registry_router

# Create our FastAPI application
app = FastAPI(
    title="MedVision API",
    description="Knee Landmark Detection Research API",
    version="1.0.0"
)


app.include_router(registry_router)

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

class AnteriorAnnotation(BaseModel):
    width: StrictInt = Field(gt=0)
    height: StrictInt = Field(gt=0)
    points: list[tuple[StrictInt | StrictFloat, StrictInt | StrictFloat] | None]


@app.post("/api/v1/annotations/validate")
def validate_annotation(annotation: AnteriorAnnotation):
    if len(annotation.points) != 20:
        raise HTTPException(status_code=422, detail="Provide exactly 20 landmark slots.")

    labelled = 0
    for landmark_id, point in enumerate(annotation.points, start=1):
        if point is None:
            continue

        if landmark_id > 12:
            raise HTTPException(
                status_code=422,
                detail=f"Landmark {landmark_id} must be null for an anterior crop.",
            )

        x, y = point
        if not (0 <= x < annotation.width and 0 <= y < annotation.height):
            raise HTTPException(
                status_code=422,
                detail=f"Landmark {landmark_id} is outside the crop.",
            )

        labelled += 1

    if labelled == 0:
        raise HTTPException(status_code=422, detail="Label at least one landmark.")

    return {"valid": True, "labelled": labelled}
