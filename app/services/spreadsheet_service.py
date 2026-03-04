import pandas as pd
from pathlib import Path
from typing import List, Dict
import logging

logger = logging.getLogger(__name__)

# Flexible column name mappings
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
    """Normalize column names to lowercase with underscores."""
    df.columns = [
        col.strip().lower().replace(" ", "_").replace("-", "_")
        for col in df.columns
    ]
    return df


def _find_column(df: pd.DataFrame, aliases: List[str]) -> str | None:
    for alias in aliases:
        if alias in df.columns:
            return alias
    return None


def parse_spreadsheet(file_path: str) -> List[Dict]:
    """
    Parse an Excel (.xlsx) or CSV spreadsheet.

    Expected columns (flexible, case-insensitive):
      - Product ID: product_id / productid / prod_id / id / sku / etc.
      - Image: imagefile / image_file / image_url / img / etc.
      - Prompt: prompt / custom_prompt / description (optional)

    Returns list of dicts with keys: product_id, image_file, prompt
    """
    path = Path(file_path)

    if path.suffix.lower() == ".csv":
        df = pd.read_csv(file_path, dtype=str)
    else:
        df = pd.read_excel(file_path, dtype=str)

    df = _normalize_columns(df)
    df = df.dropna(how="all")

    product_id_col = _find_column(df, PRODUCT_ID_ALIASES)
    if not product_id_col:
        available = list(df.columns)
        raise ValueError(
            f"Cannot find Product ID column. "
            f"Available columns: {available}. "
            f"Expected one of: {PRODUCT_ID_ALIASES}"
        )

    image_col = _find_column(df, IMAGE_ALIASES)
    prompt_col = _find_column(df, PROMPT_ALIASES)

    items = []
    for idx, row in df.iterrows():
        product_id = str(row[product_id_col]).strip()
        if not product_id or product_id.lower() == "nan":
            continue

        image_val = None
        if image_col:
            raw = str(row.get(image_col, "")).strip()
            image_val = raw if raw and raw.lower() != "nan" else None

        prompt_val = None
        if prompt_col:
            raw = str(row.get(prompt_col, "")).strip()
            prompt_val = raw if raw and raw.lower() != "nan" else None

        items.append({
            "product_id": product_id,
            "image_file": image_val,
            "prompt": prompt_val,
        })

    logger.info(f"Parsed {len(items)} items from spreadsheet")
    return items


def get_column_summary(file_path: str) -> Dict:
    """Return a summary of detected columns for preview."""
    path = Path(file_path)

    if path.suffix.lower() == ".csv":
        df = pd.read_csv(file_path, dtype=str, nrows=5)
    else:
        df = pd.read_excel(file_path, dtype=str, nrows=5)

    original_cols = list(df.columns)
    df = _normalize_columns(df)

    product_id_col = _find_column(df, PRODUCT_ID_ALIASES)
    image_col = _find_column(df, IMAGE_ALIASES)
    prompt_col = _find_column(df, PROMPT_ALIASES)

    # Count total rows
    if path.suffix.lower() == ".csv":
        total_df = pd.read_csv(file_path, dtype=str)
    else:
        total_df = pd.read_excel(file_path, dtype=str)
    total_df = _normalize_columns(total_df).dropna(how="all")

    return {
        "columns": original_cols,
        "total_rows": len(total_df),
        "detected": {
            "product_id": product_id_col,
            "image": image_col,
            "prompt": prompt_col,
        },
        "preview": df.head(5).fillna("").to_dict(orient="records"),
    }
