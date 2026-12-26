from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="Traditional RAG Application")

FRONTEND_DIR = BASE_DIR / "frontend"
app.mount( "/static",StaticFiles(directory=FRONTEND_DIR),name="static")
templates = Jinja2Templates(directory=FRONTEND_DIR)


@app.get("/")
async def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html"
    )  