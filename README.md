# AutoClean — Intelligent Data Preprocessing Engine

Automatically preprocess and clean messy datasets.  
Supports **CSV**, **Excel (.xlsx/.xls)**, and **JSON** — via file upload or URL.

---

## Features

| Step | What it does |
|---|---|
| **Type Inference** | Auto-detects and casts object columns to numeric, datetime, or boolean |
| **Missing Values** | Smart fill (median for numeric, mode for categorical, ffill for dates) |
| **Duplicates** | Detects and removes exact duplicate rows |
| **Outlier Handling** | IQR-based Winsorization (cap) or row removal |
| **Download** | Export cleaned data as CSV, Excel, or JSON |

---

## Quick Start

### 1. Install dependencies
```bash
pip install pandas numpy scikit-learn openpyxl xlrd requests flask flask-cors
```

### 2. Run the CLI (no server needed)
```bash
# Use the bundled sample messy dataset
python run_cleaner.py

# Use your own file
python run_cleaner.py --file data.csv

# Use a URL
python run_cleaner.py --url https://example.com/dataset.csv

# Customise options
python run_cleaner.py --file data.xlsx \
    --missing smart \       # smart | mean | drop
    --outliers cap \        # cap | remove
    --out cleaned.csv \
    --report report.json
```

### 3. Use in Python directly
```python
from cleaner import auto_clean, export_cleaned, export_report

# From local file
cleaned_df, report = auto_clean("my_data.csv")

# From URL
cleaned_df, report = auto_clean("https://example.com/data.xlsx")

# From bytes (e.g., web upload)
with open("data.csv", "rb") as f:
    cleaned_df, report = auto_clean(f.read(), file_ext="csv")

# Export
export_cleaned(cleaned_df, "cleaned.csv")
export_report(report, "report.json")

print(report["summary"])
```

### 4. Run the Web UI + API server
```bash
python server.py
# Open http://localhost:5050 in your browser
# Serve index.html from the same folder for the UI
```

---

## Configuration Options

| Parameter | Options | Default | Description |
|---|---|---|---|
| `missing_strategy` | `smart`, `mean`, `drop` | `smart` | How to handle NaN values |
| `outlier_method` | `cap`, `remove` | `cap` | Winsorize or drop outlier rows |
| `remove_dups` | `True`, `False` | `True` | Remove exact duplicate rows |

---

## Sample Dataset

A realistic 530-row messy dataset is included: `sample_messy_dataset.csv`

It contains intentional problems:
- ~20% missing values across all columns
- 30 duplicate rows
- Invalid ages (negative, >150) and salaries (999999)
- Bad datetime strings ("not-a-date")
- Mixed boolean representations ("Yes", "1", "True")
- Invalid emails

---

## API Endpoints (Flask server)

### `POST /api/clean`
Upload a file or pass a URL. Returns the cleaned file as a download.

**Form fields:**
- `file` — multipart file upload
- `url` — dataset URL (alternative to file)
- `missing` — `smart` | `mean` | `drop`
- `outliers` — `cap` | `remove`
- `dupes` — `true` | `false`
- `out_fmt` — `csv` | `xlsx` | `json`

**Response headers include:**
- `X-Cleaning-Report` — JSON summary of changes made

### `POST /api/profile`
Returns a JSON data profile of the raw file (no cleaning applied).

---

## File Structure

```
data_cleaner/
├── cleaner.py               ← Core engine (import this)
├── run_cleaner.py           ← CLI entry point
├── server.py                ← Flask API + web server
├── index.html               ← Web UI
├── sample_messy_dataset.csv ← Demo dataset
└── README.md
```
