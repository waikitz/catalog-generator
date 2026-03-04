import os
import uuid
import pandas as pd
from pathlib import Path
from typing import List, Dict, Optional
import logging

logger = logging.getLogger(__name__)

PRODUCT_ID_ALIASES = [
    "product_id", "productid", "prod_id", "prodid", "id",
    "product", "item_id", "itemid", "sku",
]
IMAGE_ALIASES = [
    "imagefile", "image_file", "image", "image_url", "imageurl",
    "img", "source_image", "photo", "picture", "file",
]
PROMPT_ALIASES = [
    "prompt", "custom_prompt", "description", "caption", "note",
]


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = [
        col.strip().lower().replace(" ", "_").replace("-", "_")
        for col in df.columns
    ]
    return df


def _find_column(df: pd.DataFrame, aliases: List[str]) -> Optional[str]:
    for alias in aliases:
        if alias in df.columns:
            return alias
    return None


def _detect_ext(img_bytes: bytes, fallback: str = ".png") -> str:
    if img_bytes[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if img_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if img_bytes[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if img_bytes[:4] == b"RIFF" and img_bytes[8:12] == b"WEBP":
        return ".webp"
    return fallback


def extract_embedded_images(file_path: str, output_dir: str) -> Dict[int, str]:
    """
    Extract images embedded directly inside an Excel file.
    Returns dict: pandas 0-based row index -> saved file path.
    Assumes 1 header row (Excel row 1), so first data row = pandas index 0.
    """
    from openpyxl import load_workbook

    os.makedirs(output_dir, exist_ok=True)
    row_to_path: Dict[int, str] = {}

    try:
        wb = load_workbook(file_path, data_only=True)
        ws = wb.active
        embedded = getattr(ws, "_images", [])

        if not embedded:
            logger.info("No embedded images in worksheet")
            return row_to_path

        logger.info(f"Found {len(embedded)} embedded image(s)")

        for img in embedded:
            try:
                anchor = img.anchor
                if hasattr(anchor, "_from"):
                    anchor_row_0idx = anchor._from.row
                elif hasattr(anchor, "row"):
                    anchor_row_0idx = anchor.row
                else:
                    continue

                # pandas index 0 = Excel row 2 = anchor row index 1
                pandas_idx = anchor_row_0idx - 1
                if pandas_idx < 0:
                    continue

                img_bytes = img._data()
                if not img_bytes:
                    continue

                ext = _detect_ext(img_bytes)
                filename = f"emb_r{anchor_row_0idx}_{uuid.uuid4().hex[:8]}{ext}"
                path = os.path.join(output_dir, filename)
                with open(path, "wb") as f:
                    f.write(img_bytes)

                row_to_path[pandas_idx] = path
                logger.info(f"  Embedded image excel_row={anchor_row_0idx+1} -> pandas_idx={pandas_idx} -> {filename}")

            except Exception as e:
                logger.warning(f"Failed to extract embedded image: {e}")

    except Exception as e:
        logger.warning(f"Could not extract embedded images: {e}")

    return row_to_path


def parse_spreadsheet(file_path: str, extract_dir: Optional[str] = None) -> List[Dict]:
    """
    Parse an Excel (.xlsx) or CSV spreadsheet.
    If extract_dir is given, embedded Excel images are extracted and matched to rows.
    Returns list of dicts: {product_id, image_file, prompt}
    """
    path = Path(file_path)

    if path.suffix.lower() == ".csv":
        df = pd.read_csv(file_path, dtype=str)
        embedded_images: Dict[int, str] = {}
    else:
        df = pd.read_excel(file_path, dtype=str)
        embedded_images = extract_embedded_images(file_path, extract_dir) if extract_dir else {}

    df = _normalize_columns(df)
    df = df.dropna(how="all")

    product_id_col = _find_column(df, PRODUCT_ID_ALIASES)
    if not product_id_col:
        raise ValueError(
            f"Cannot find Product ID column. "
            f"Available columns: {list(df.columns)}. "
            f"Expected one of: {PRODUCT_ID_ALIASES}"
        )

    image_col = _find_column(df, IMAGE_ALIASES)
    prompt_col = _find_column(df, PROMPT_ALIASES)

    items = []
    enum_idx = 0
    for _, row in df.iterrows():
        product_id = str(row[product_id_col]).strip()
        if not product_id or product_id.lower() == "nan":
            enum_idx += 1
            continue

        image_val = None
        if image_col:
            raw = str(row.get(image_col, "")).strip()
            image_val = raw if raw and raw.lower() != "nan" else None

        # Fall back to embedded image when cell value is empty
        if not image_val and enum_idx in embedded_images:
            image_val = embedded_images[enum_idx]
            logger.info(f"  Row {enum_idx}: using embedded image for '{product_id}'")

        prompt_val = None
        if prompt_col:
            raw = str(row.get(prompt_col, "")).strip()
            prompt_val = raw if raw and raw.lower() != "nan" else None

        items.append({"product_id": product_id, "image_file": image_val, "prompt": prompt_val})
        enum_idx += 1

    logger.info(
        f"Parsed {len(items)} items "
        f"({sum(1 for i in items if i['image_file'])} with images, "
        f"{len(embedded_images)} embedded)"
    )
    return items


def get_column_summary(file_path: str) -> Dict:
    path = Path(file_path)

    if path.suffix.lower() == ".csv":
        df = pd.read_csv(file_path, dtype=str, nrows=5)
        embedded_count = 0
    else:
        df = pd.read_excel(file_path, dtype=str, nrows=5)
        try:
            from openpyxl import load_workbook
            wb = load_workbook(file_path, data_only=True)
            ws = wb.active
            embedded_count = len(getattr(ws, "_images", []))
        except Exception:
            embedded_count = 0

    original_cols = list(df.columns)
    df = _normalize_columns(df)

    product_id_col = _find_column(df, PRODUCT_ID_ALIASES)
    image_col = _find_column(df, IMAGE_ALIASES)
    prompt_col = _find_column(df, PROMPT_ALIASES)

    if path.suffix.lower() == ".csv":
        total_df = pd.read_csv(file_path, dtype=str)
    else:
        total_df = pd.read_excel(file_path, dtype=str)
    total_df = _normalize_columns(total_df).dropna(how="all")

    return {
        "columns": original_cols,
        "total_rows": len(total_df),
        "embedded_images": embedded_count,
        "detected": {
            "product_id": product_id_col,
            "image": image_col,
            "prompt": prompt_col,
        },
        "preview": df.head(5).fillna("").to_dict(orient="records"),
    }
