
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
