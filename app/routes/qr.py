import io

import qrcode
from PIL import Image
from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from app.config import settings

router = APIRouter()


@router.get("/qr", response_class=StreamingResponse)
async def qr_code(
    size: int = Query(default=256, ge=64, le=1024, description="Output image size in pixels"),
) -> StreamingResponse:
    url = settings.base_url.rstrip("/") + "/"

    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(url)
    qr.make(fit=True)

    # Generate at native resolution, then resize to the exact requested pixel size.
    # NEAREST preserves sharp QR module edges without blurring.
    pil_img: Image.Image = qr.make_image(fill_color="black", back_color="white").get_image()
    pil_img = pil_img.resize((size, size), Image.NEAREST)

    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    buf.seek(0)

    return StreamingResponse(buf, media_type="image/png")