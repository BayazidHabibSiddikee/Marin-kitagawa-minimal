import os
import re
from fastapi import FastAPI, Request, UploadFile, File, Form
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

# Import the main async generator from marin
from marin import main as marin_main

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

UPLOAD_FOLDER = 'static/uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs('static/generated', exist_ok=True)


# ── Routes ────────────────────────────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
async def get_index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/chat", response_class=HTMLResponse)
async def get_chat(request: Request):
    return templates.TemplateResponse("chat.html", {"request": request})

@app.post("/upload")
async def upload_image(image: UploadFile = File(...)):
    """Handle image uploads from the chat UI."""
    if not image.filename:
        return "No filename", 400
    
    # Secure filename without needing Flask's werkzeug
    filename = re.sub(r'[^a-zA-Z0-9_.-]', '_', image.filename)
    filepath = os.path.join(UPLOAD_FOLDER, filename)
    
    with open(filepath, "wb") as buf:
        buf.write(await image.read())
    return "OK", 200

@app.post("/message")
async def handle_message(message: str = Form(...), image: UploadFile = File(None)):
    """
    Receives text + optional image from frontend.
    Passes them to marin_main, which yields chunks back to the browser instantly.
    """
    image_path = None
    
    if image and image.filename:
        # Secure the filename
        filename = re.sub(r'[^a-zA-Z0-9_.-]', '_', image.filename)
        image_path = os.path.join(UPLOAD_FOLDER, filename)
        
        # Save the file
        with open(image_path, "wb") as buf:
            buf.write(await image.read())
            
        # GET ABSOLUTE PATH - Crucial for Ollama Cloud/Vision models on VPS
        image_path = os.path.abspath(image_path)

    # Stream the response straight to the frontend
    return StreamingResponse(
        marin_main(message, image_path=image_path), 
        media_type="text/plain"
    )

if __name__ == '__main__':
    import uvicorn
    # Bind to 0.0.0.0 so you can access it from outside the VPS
    uvicorn.run(app, host="0.0.0.0", port=5069)
