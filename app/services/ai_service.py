import os
import uuid
import logging
from pathlib import Path

from google import genai
from google.genai import types

logger = logging.getLogger(__name__)

MIME_MAP = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def get_client(api_key: str) -> genai.Client:
    return genai.Client(api_key=api_key)


def process_prompt(prompt: str, product_id: str) -> str:
    """Replace template variables in prompt."""
    return prompt.replace("{Prod_id}", product_id)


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
    All images are sent together as parts so the model sees them simultaneously.
    """
    if not api_key:
        raise ValueError("Gemini API key is not configured. Please set it in Settings.")

    processed_prompt = process_prompt(prompt, product_id)
    client = get_client(api_key)

    img_parts = []
    for path in source_image_paths:
        suffix = Path(path).suffix.lower()
        mime_type = MIME_MAP.get(suffix, "image/jpeg")
        with open(path, "rb") as f:
            img_parts.append(types.Part.from_bytes(data=f.read(), mime_type=mime_type))
    all_parts = img_parts + [types.Part.from_text(text=processed_prompt)]

    logger.info(
        f"Generating catalog image for product {product_id} "
        f"using {len(source_image_paths)} source image(s) with model {model_name}"
    )

    response = client.models.generate_content(
        model=model_name,
        contents=[types.Content(parts=all_parts)],
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE", "TEXT"],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            tool_config=types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode="NONE"),
            ),
        ),
    )

    generated_image_data = None
    generated_mime = "image/jpeg"
    text_response = None
    finish_reason = None
    if response.candidates:
        candidate = response.candidates[0]
        finish_reason = getattr(candidate, "finish_reason", None)
        logger.info(f"Multi-image response: finish_reason={finish_reason}, candidates={len(response.candidates)}")
        resp_parts = getattr(candidate.content, "parts", None) or []
        for part in resp_parts:
            if hasattr(part, "inline_data") and part.inline_data:
                if part.inline_data.mime_type.startswith("image/"):
                    generated_image_data = part.inline_data.data
                    generated_mime = part.inline_data.mime_type
                    break
            elif hasattr(part, "text") and part.text:
                text_response = part.text
    else:
        logger.warning(f"Multi-image response has no candidates. Prompt feedback: {getattr(response, 'prompt_feedback', None)}")

    if text_response:
        logger.info(f"Model text response (no image generated): {text_response[:500]}")

    # If multi-image call fails with MALFORMED_FUNCTION_CALL and we have >1 image,
    # fall back to using only the first image (model limitation with this model).
    if not generated_image_data and "MALFORMED_FUNCTION_CALL" in str(finish_reason):
        if len(source_image_paths) > 1:
            logger.warning(
                f"Model returned MALFORMED_FUNCTION_CALL for {len(source_image_paths)} images. "
                f"Falling back to first image only."
            )
            return generate_catalog_image(
                source_image_path=source_image_paths[0],
                prompt=prompt,
                product_id=product_id,
                output_dir=output_dir,
                api_key=api_key,
                model_name=model_name,
            )

    if not generated_image_data:
        detail = f'Model replied with text instead of an image: "{text_response[:200]}"' if text_response else \
                 "No image was returned by the AI model. Ensure your model supports image generation (response_modalities=[\"IMAGE\"])."
        raise ValueError(detail)

    ext_map = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
    ext = ext_map.get(generated_mime, ".jpg")
    safe_product_id = "".join(c if c.isalnum() or c in "-_" else "_" for c in product_id)
    filename = f"{safe_product_id}_{uuid.uuid4().hex[:8]}{ext}"
    output_path = os.path.join(output_dir, filename)

    os.makedirs(output_dir, exist_ok=True)
    with open(output_path, "wb") as f:
        f.write(generated_image_data)

    logger.info(f"Saved generated image: {output_path}")
    return {"path": output_path, "filename": filename, "mime_type": generated_mime}


def generate_catalog_image(
    source_image_path: str,
    prompt: str,
    product_id: str,
    output_dir: str,
    api_key: str,
    model_name: str,
) -> dict:
    """
    Generate a catalog image from a source product image using Gemini.
    Returns dict with path, filename, mime_type.
    """
    if not api_key:
        raise ValueError("Gemini API key is not configured. Please set it in Settings.")

    processed_prompt = process_prompt(prompt, product_id)

    client = get_client(api_key)

    suffix = Path(source_image_path).suffix.lower()
    mime_type = MIME_MAP.get(suffix, "image/jpeg")

    with open(source_image_path, "rb") as f:
        image_bytes = f.read()

    logger.info(f"Generating catalog image for product {product_id} using model {model_name}")

    response = client.models.generate_content(
        model=model_name,
        contents=[
            types.Content(
                parts=[
                    types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                    types.Part.from_text(text=processed_prompt),
                ]
            )
        ],
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE", "TEXT"],
        ),
    )

    # Extract generated image from response
    generated_image_data = None
    generated_mime = "image/jpeg"

    if response.candidates:
        for part in response.candidates[0].content.parts:
            if hasattr(part, "inline_data") and part.inline_data:
                if part.inline_data.mime_type.startswith("image/"):
                    generated_image_data = part.inline_data.data
                    generated_mime = part.inline_data.mime_type
                    break

    if not generated_image_data:
        # Try to extract from response.text if it's a URL or base64
        raise ValueError(
            "No image was returned by the AI model. "
            "Ensure your model supports image generation output (response_modalities=['IMAGE'])."
        )

    ext_map = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
    }
    ext = ext_map.get(generated_mime, ".jpg")
    safe_product_id = "".join(c if c.isalnum() or c in "-_" else "_" for c in product_id)
    filename = f"{safe_product_id}_{uuid.uuid4().hex[:8]}{ext}"
    output_path = os.path.join(output_dir, filename)

    os.makedirs(output_dir, exist_ok=True)
    with open(output_path, "wb") as f:
        f.write(generated_image_data)

    logger.info(f"Saved generated image: {output_path}")
    return {
        "path": output_path,
        "filename": filename,
        "mime_type": generated_mime,
    }
