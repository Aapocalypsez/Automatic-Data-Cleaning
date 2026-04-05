"""
AutoClean - Intelligent Data Preprocessing & Cleaning Engine
Supports: CSV, Excel (.xlsx), JSON | File upload & URL
"""

import pandas as pd
import numpy as np
import json
import io
import requests
import warnings
from datetime import datetime

warnings.filterwarnings('ignore')


# ─────────────────────────────────────────────────────────────
# 1. LOADER — supports file path, URL, or raw bytes
# ─────────────────────────────────────────────────────────────

def load_data(source, file_ext=None):
    """
    Load data from:
      - local file path (str ending in .csv / .xlsx / .json)
      - HTTP/HTTPS URL
      - bytes/BytesIO object (from a web upload) + file_ext hint
    Returns a raw DataFrame and the detected format.
    """
    def _read(bytes_or_path, ext):
        ext = ext.lower().lstrip(".")
        if ext == "csv":
            return pd.read_csv(bytes_or_path)
        elif ext in ("xlsx", "xls"):
            return pd.read_excel(bytes_or_path, engine="openpyxl")
        elif ext == "json":
            return pd.read_json(bytes_or_path)
        else:
            raise ValueError(f"Unsupported file type: .{ext}")

    if isinstance(source, (bytes, bytearray)):
        if not file_ext:
            raise ValueError("file_ext required when source is raw bytes.")
        df = _read(io.BytesIO(source), file_ext)
        fmt = file_ext.lower().lstrip(".")

    elif hasattr(source, "read"):          # file-like object (BytesIO, etc.)
        if not file_ext:
            raise ValueError("file_ext required for file-like objects.")
        df = _read(source, file_ext)
        fmt = file_ext.lower().lstrip(".")

    elif isinstance(source, str) and source.startswith(("http://", "https://")):
        # Derive extension from URL
        url_path = source.split("?")[0].split("#")[0]
        ext = url_path.rsplit(".", 1)[-1] if "." in url_path else (file_ext or "csv")
        resp = requests.get(source, timeout=30)
        resp.raise_for_status()
        df = _read(io.BytesIO(resp.content), ext)
        fmt = ext.lower().lstrip(".")

    elif isinstance(source, str):          # local file path
        ext = source.rsplit(".", 1)[-1]
        df = _read(source, ext)
        fmt = ext.lower().lstrip(".")

    else:
        raise TypeError(f"Unsupported source type: {type(source)}")

    return df, fmt


# ─────────────────────────────────────────────────────────────
# 2. PROFILER — understand the raw data before touching it
# ─────────────────────────────────────────────────────────────

def profile_data(df):
    """Return a rich profile dict for the UI report card."""
    profile = {
        "shape": {"rows": int(df.shape[0]), "cols": int(df.shape[1])},
        "columns": {},
        "duplicates": int(df.duplicated().sum()),
        "total_missing": int(df.isnull().sum().sum()),
        "missing_pct": round(df.isnull().sum().sum() / df.size * 100, 2),
    }
    for col in df.columns:
        s = df[col]
        col_info = {
            "dtype": str(s.dtype),
            "missing": int(s.isnull().sum()),
            "missing_pct": round(s.isnull().sum() / len(s) * 100, 2),
            "unique": int(s.nunique()),
            "sample": [str(v) for v in s.dropna().head(3).tolist()],
        }
        if pd.api.types.is_numeric_dtype(s):
            col_info.update({
                "mean": round(float(s.mean()), 4) if not s.empty else None,
                "std": round(float(s.std()), 4) if not s.empty else None,
                "min": float(s.min()) if not s.empty else None,
                "max": float(s.max()) if not s.empty else None,
            })
        profile["columns"][col] = col_info
    return profile


# ─────────────────────────────────────────────────────────────
# 3. TYPE INFERENCER — smart column type detection
# ─────────────────────────────────────────────────────────────

BOOL_MAP = {
    "yes": True, "no": False,
    "true": True, "false": False,
    "1": True, "0": False,
    "y": True, "n": False,
}

def _try_numeric(s):
    try:
        return pd.to_numeric(s, errors="raise"), "numeric"
    except Exception:
        return None, None

def _try_datetime(s):
    try:
        converted = pd.to_datetime(s, infer_datetime_format=True, errors="raise")
        return converted, "datetime"
    except Exception:
        return None, None

def _try_bool(s):
    lowered = s.str.strip().str.lower()
    if lowered.isin(list(BOOL_MAP.keys()) + [np.nan]).all():
        return lowered.map(BOOL_MAP), "bool"
    return None, None

def fix_dtypes(df, log):
    """Attempt to cast each object column to a better type."""
    df = df.copy()
    for col in df.select_dtypes(include="object").columns:
        non_null = df[col].dropna().astype(str)
        if non_null.empty:
            continue

        # Try bool first (most specific)
        result, kind = _try_bool(non_null)
        if kind:
            mapped = df[col].apply(
                lambda x: BOOL_MAP.get(str(x).strip().lower(), pd.NA) if pd.notna(x) else pd.NA
            )
            df[col] = pd.array(mapped, dtype="boolean")
            log.append(f"[dtype] '{col}': object → boolean")
            continue

        # Try numeric
        result, kind = _try_numeric(non_null)
        if kind:
            df[col] = pd.to_numeric(df[col], errors="coerce")
            log.append(f"[dtype] '{col}': object → numeric")
            continue

        # Try datetime
        result, kind = _try_datetime(non_null)
        if kind:
            df[col] = pd.to_datetime(df[col], infer_datetime_format=True, errors="coerce")
            log.append(f"[dtype] '{col}': object → datetime")
            continue

    return df


# ─────────────────────────────────────────────────────────────
# 4. MISSING VALUE HANDLER
# ─────────────────────────────────────────────────────────────

def handle_missing(df, strategy="smart", log=None):
    """
    strategy:
      "smart"  — numeric → median, categorical → mode, datetime → forward-fill
      "mean"   — numeric → mean, rest → mode
      "drop"   — drop rows with any missing value
    """
    if log is None:
        log = []
    df = df.copy()
    total_before = df.isnull().sum().sum()

    if strategy == "drop":
        before = len(df)
        df.dropna(inplace=True)
        log.append(f"[missing] Dropped {before - len(df)} rows with missing values.")
        return df

    for col in df.columns:
        missing_count = df[col].isnull().sum()
        if missing_count == 0:
            continue

        # Boolean columns — fill with mode
        if pd.api.types.is_bool_dtype(df[col]) or str(df[col].dtype) == "boolean":
            mode_val = df[col].mode()
            fill = mode_val[0] if not mode_val.empty else False
            df[col] = df[col].fillna(fill)
            log.append(f"[missing] '{col}': filled {missing_count} NaNs with mode ({fill})")

        elif pd.api.types.is_numeric_dtype(df[col]):
            fill_val = df[col].median() if strategy == "smart" else df[col].mean()
            df[col].fillna(round(fill_val, 4), inplace=True)
            log.append(f"[missing] '{col}': filled {missing_count} NaNs with {'median' if strategy=='smart' else 'mean'} ({round(fill_val,4)})")

        elif pd.api.types.is_datetime64_any_dtype(df[col]):
            df[col].fillna(method="ffill", inplace=True)
            df[col].fillna(method="bfill", inplace=True)
            log.append(f"[missing] '{col}': filled {missing_count} NaTs with forward/back-fill")

        else:
            mode_val = df[col].mode()
            if not mode_val.empty:
                df[col].fillna(mode_val[0], inplace=True)
                log.append(f"[missing] '{col}': filled {missing_count} NaNs with mode ('{mode_val[0]}')")
            else:
                df[col].fillna("Unknown", inplace=True)
                log.append(f"[missing] '{col}': filled {missing_count} NaNs with 'Unknown'")

    total_after = df.isnull().sum().sum()
    log.append(f"[missing] Total: {total_before} → {total_after} missing values.")
    return df


# ─────────────────────────────────────────────────────────────
# 5. DUPLICATE REMOVER
# ─────────────────────────────────────────────────────────────

def remove_duplicates(df, log):
    before = len(df)
    df = df.drop_duplicates().reset_index(drop=True)
    removed = before - len(df)
    log.append(f"[duplicates] Removed {removed} duplicate rows. ({before} → {len(df)})")
    return df


# ─────────────────────────────────────────────────────────────
# 6. OUTLIER HANDLER — IQR method
# ─────────────────────────────────────────────────────────────

def handle_outliers(df, method="cap", log=None):
    """
    method:
      "cap"    — Winsorise values to [Q1-1.5·IQR, Q3+1.5·IQR]
      "remove" — Drop rows containing outliers
    """
    if log is None:
        log = []
    df = df.copy()
    numeric_cols = df.select_dtypes(include=[np.number]).columns

    for col in numeric_cols:
        Q1 = df[col].quantile(0.25)
        Q3 = df[col].quantile(0.75)
        IQR = Q3 - Q1
        lower = Q1 - 1.5 * IQR
        upper = Q3 + 1.5 * IQR

        outlier_mask = (df[col] < lower) | (df[col] > upper)
        count = outlier_mask.sum()
        if count == 0:
            continue

        if method == "cap":
            df[col] = df[col].clip(lower=lower, upper=upper)
            log.append(f"[outlier] '{col}': capped {count} outliers to [{lower:.2f}, {upper:.2f}]")
        elif method == "remove":
            df = df[~outlier_mask]
            log.append(f"[outlier] '{col}': removed {count} rows with outliers")

    if method == "remove":
        df = df.reset_index(drop=True)

    return df


# ─────────────────────────────────────────────────────────────
# 7. MAIN PIPELINE
# ─────────────────────────────────────────────────────────────

def clean_dataframe(
    df_raw,
    missing_strategy="smart",
    outlier_method="cap",
    remove_dups=True,
):
    """
    Full pipeline:
      1. Profile raw data
      2. Fix data types
      3. Remove duplicates (optional)
      4. Handle missing values
      5. Handle outliers
      6. Profile cleaned data
    Returns: (cleaned_df, report_dict)
    """
    log = []
    started = datetime.now()

    raw_profile = profile_data(df_raw)

    # Step 1: Fix dtypes
    df = fix_dtypes(df_raw.copy(), log)

    # Step 2: Remove duplicates
    if remove_dups:
        df = remove_duplicates(df, log)

    # Step 3: Handle missing values
    df = handle_missing(df, strategy=missing_strategy, log=log)

    # Step 4: Handle outliers
    df = handle_outliers(df, method=outlier_method, log=log)

    clean_profile = profile_data(df)

    report = {
        "started": started.isoformat(),
        "duration_ms": int((datetime.now() - started).total_seconds() * 1000),
        "raw": raw_profile,
        "clean": clean_profile,
        "steps_applied": log,
        "summary": {
            "rows_before": raw_profile["shape"]["rows"],
            "rows_after": clean_profile["shape"]["rows"],
            "rows_removed": raw_profile["shape"]["rows"] - clean_profile["shape"]["rows"],
            "missing_before": raw_profile["total_missing"],
            "missing_after": clean_profile["total_missing"],
            "duplicates_removed": raw_profile["duplicates"],
        },
    }

    return df, report


def auto_clean(
    source,
    file_ext=None,
    missing_strategy="smart",
    outlier_method="cap",
    remove_dups=True,
):
    """
    All-in-one entry point.

    Parameters
    ----------
    source          : file path (str), URL (str), bytes, or file-like object
    file_ext        : 'csv', 'xlsx', or 'json'  (needed for bytes/file-like)
    missing_strategy: 'smart' | 'mean' | 'drop'
    outlier_method  : 'cap' | 'remove'
    remove_dups     : bool

    Returns
    -------
    cleaned_df : pd.DataFrame
    report     : dict
    """
    df_raw, fmt = load_data(source, file_ext)
    print(f"✅ Loaded {df_raw.shape[0]} rows × {df_raw.shape[1]} cols  [{fmt.upper()}]")
    cleaned_df, report = clean_dataframe(
        df_raw,
        missing_strategy=missing_strategy,
        outlier_method=outlier_method,
        remove_dups=remove_dups,
    )
    return cleaned_df, report


# ─────────────────────────────────────────────────────────────
# 8. EXPORT HELPERS
# ─────────────────────────────────────────────────────────────

def export_cleaned(df, path, fmt=None):
    """Save cleaned DataFrame. fmt auto-detected from path extension."""
    if fmt is None:
        fmt = path.rsplit(".", 1)[-1].lower()
    if fmt == "csv":
        df.to_csv(path, index=False)
    elif fmt in ("xlsx", "xls"):
        df.to_excel(path, index=False, engine="openpyxl")
    elif fmt == "json":
        df.to_json(path, orient="records", indent=2)
    else:
        raise ValueError(f"Unsupported export format: {fmt}")
    print(f"💾 Saved cleaned file → {path}")


def export_report(report, path="cleaning_report.json"):
    with open(path, "w") as f:
        json.dump(report, f, indent=2, default=str)
    print(f"📄 Report saved → {path}")
