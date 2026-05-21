import base64
import io
import os

import numpy as np
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from openai import OpenAI
from PIL import Image

load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
app = FastAPI()

os.makedirs("static", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def root():
    return FileResponse("static/index.html")


@app.post("/generate")
async def generate(
    ad_image: UploadFile = File(...),
    product_image: UploadFile = File(...),
    mask_data: str = Form(...),
):
    ad_bytes = await ad_image.read()
    product_bytes = await product_image.read()

    if not ad_bytes or not product_bytes:
        raise HTTPException(status_code=400, detail="Rasmlar yuborilmadi")

    # Decode base64 canvas mask
    raw = mask_data.split(",")[1] if "," in mask_data else mask_data
    mask_bytes = base64.b64decode(raw)

    # Use GPT-4o Vision to analyze the new product and write a replacement prompt
    product_b64 = base64.b64encode(product_bytes).decode()
    ad_b64 = base64.b64encode(ad_bytes).decode()

    vision_resp = client.chat.completions.create(
        model="gpt-4.5-preview",
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": (
                        "You are an expert photo editor. I have an advertisement image and a new product "
                        "variant I want to place in it (e.g. different flavor of the same product).\n\n"
                        "Image 1 = the advertisement. Image 2 = the new product to insert.\n\n"
                        "Write a concise prompt (max 80 words) for inpainting the new product into the "
                        "advertisement's marked area. The result must: match the exact product from image 2, "
                        "keep the same angle and lighting as the original product in image 1, look photorealistic "
                        "and seamlessly integrated, preserve the ad background completely."
                    ),
                },
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{ad_b64}"}},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{product_b64}"}},
            ],
        }],
        max_tokens=150,
    )
    prompt = vision_resp.choices[0].message.content

    # Resize ad image to 1024x1024 (required by OpenAI edit API)
    ad_img = Image.open(io.BytesIO(ad_bytes)).convert("RGBA")
    ad_resized = ad_img.resize((1024, 1024), Image.LANCZOS)

    # Build OpenAI-format mask: opaque = keep, transparent = replace
    mask_img = Image.open(io.BytesIO(mask_bytes)).convert("RGBA")
    mask_img = mask_img.resize((1024, 1024), Image.LANCZOS)
    mask_arr = np.array(mask_img)

    painted = (mask_arr[:, :, 0] > 20) | (mask_arr[:, :, 1] > 20) | (mask_arr[:, :, 2] > 20)

    openai_mask = np.zeros((1024, 1024, 4), dtype=np.uint8)
    openai_mask[:, :, 3] = 255      # fully opaque = keep by default
    openai_mask[painted, 3] = 0     # transparent = replace where user painted

    ad_buf = io.BytesIO()
    ad_resized.save(ad_buf, format="PNG")
    ad_buf.seek(0)

    mask_buf = io.BytesIO()
    Image.fromarray(openai_mask, "RGBA").save(mask_buf, format="PNG")
    mask_buf.seek(0)

    response = client.images.edit(
        model="gpt-image-2",
        image=("ad.png", ad_buf, "image/png"),
        mask=("mask.png", mask_buf, "image/png"),
        prompt=prompt,
        n=1,
        size="1024x1024",
    )

    item = response.data[0]
    result_b64 = getattr(item, "b64_json", None)
    if result_b64:
        return JSONResponse({"image": f"data:image/png;base64,{result_b64}", "prompt": prompt})
    return JSONResponse({"image_url": item.url, "prompt": prompt})
