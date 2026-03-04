import os
import uuid
import logging

from google import genai
from google.genai import types
from PIL import Image

logger = logging.getLogger(__name__)


def get_client(api_key: str) -> genai.Client:
    return genai.Client(api_key=api_key)


def process_prompt(prompt: str, product_id: str) -> str:
    """Replace template variables in prompt."""
    return prompt.replace("{Prod_id}", product_id)


def _extract_image_from_response(response) -> tuple:
    """Return (image_bytes, mime_type, text_response) from a Gemini response."""
    generated_mime = "image/jpeg"
    text_response = None

    if not response.candidates:
        logger.warning(f"Response has no candidates. Prompt feedback: {getattr(response, 'prompt_feedback', None)}")
        return None, generated_mime, None

    candidate = response.candidates[0]
    finish_reason = getattr(candidate, "finish_reason", None)
    logger.info(f"Response: finish_reason={finish_reason}, candidates={len(response.candidates)}")

    parts = getattr(candidate.content, "parts", None) or []
    for part in parts:
        if hasattr(part, "inline_data") and part.inline_data:
            if part.inline_data.mime_type.startswith("image/"):
                if text_response:
                    logger.info(f"Model text response: {text_response[:500]}")
                return part.inline_data.data, part.inline_data.mime_type, text_response
        elif hasattr(part, "text") and part.text:
            text_response = part.text

    if text_response:
        logger.info(f"Model text response (no image generated): {text_response[:500]}")
    return None, generated_mime, text_response


def _save_image(image_data: bytes, mime_type: str, product_id: str, output_dir: str) -> dict:
    ext_map = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
    ext = ext_map.get(mime_type, ".jpg")
    safe_product_id = "".join(c if c.isalnum() or c in "-_" else "_" for c in product_id)
    filename = f"{safe_product_id}_{uuid.uuid4().hex[:8]}{ext}"
    output_path = os.path.join(output_dir, filename)
    os.makedirs(output_dir, exist_ok=True)
    with open(output_path, "wb") as f:
        f.write(image_data)
    logger.info(f"Saved generated image: {output_path}")
    return {"path": output_path, "filename": filename, "mime_type": mime_type}


def _no_image_error(text_response):
    if text_response:
        return ValueError(f'Model replied with text instead of an image: "{text_response[:200]}"')
    return ValueError(
        "No image was returned by the AI model. "
        "Ensure your model supports image generation (response_modalities=[\"IMAGE\"])."
    )


def generate_catalog_image_multi(
    source_image_paths: list,
    prompt: str,
    product_id: str,
    output_dir: str,
    api_key: str,
    model_name: str,
) -> dict:
    """
    Generate a catalog image from multiple source images in a single API call.
    Images are loaded via PIL and passed as a flat content list so the model
    sees them all simultaneously without triggering function-call behaviour.
    """
    if not api_key:
        raise ValueError("Gemini API key is not configured. Please set it in Settings.")

    processed_prompt = process_prompt(prompt, product_id)
    client = get_client(api_key)

    # Load images with PIL — raises on failure, never None
    pil_images = []
    for path in source_image_paths:
        try:
            pil_images.append(Image.open(path))
        except Exception as e:
            logger.warning(f"Could not open image {path}: {e}")

    if not pil_images:
        raise ValueError("No valid images could be loaded.")

    # Flat list: [img1, img2, ..., prompt_text] — mirrors the snippet approach
    content_parts = pil_images + [processed_prompt]

    logger.info(
        f"Generating catalog image for product {product_id} "
        f"using {len(pil_images)} source image(s) with model {model_name}"
    )

    response = client.models.generate_content(
        model=model_name,
        contents=content_parts,
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE", "TEXT"],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        ),
    )

    image_data, mime_type, text_response = _extract_image_from_response(response)

    # Fall back to first image only if model can't handle multiple images
    if not image_data and len(pil_images) > 1:
        logger.warning(f"Multi-image call returned no image. Falling back to first image only.")
        return generate_catalog_image(
            source_image_path=source_image_paths[0],
            prompt=prompt,
            product_id=product_id,
            output_dir=output_dir,
            api_key=api_key,
            model_name=model_name,
        )

    if not image_data:
        raise _no_image_error(text_response)

    return _save_image(image_data, mime_type, product_id, output_dir)


def generate_catalog_image(
    source_image_path: str,
    prompt: str,
    product_id: str,
    output_dir: str,
    api_key: str,
    model_name: str,
) -> dict:
    """
    Generate a catalog image from a single source product image using Gemini.
    Returns dict with path, filename, mime_type.
    """
    if not api_key:
        raise ValueError("Gemini API key is not configured. Please set it in Settings.")

    processed_prompt = process_prompt(prompt, product_id)
    client = get_client(api_key)

    pil_image = Image.open(source_image_path)

    logger.info(f"Generating catalog image for product {product_id} using model {model_name}")

    response = client.models.generate_content(
        model=model_name,
        contents=[pil_image, processed_prompt],
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE", "TEXT"],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        ),
    )

    image_data, mime_type, text_response = _extract_image_from_response(response)

    if not image_data:
        raise _no_image_error(text_response)

    return _save_image(image_data, mime_type, product_id, output_dir)
