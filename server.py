"""
AutoClean API Server  — Flask backend
"""

from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import pandas as pd
import io, json, os, tempfile
from cleaner import auto_clean, load_data, clean_dataframe, export_cleaned

# Always resolve paths relative to THIS file's directory
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__, static_folder=BASE_DIR, static_url_path='')
CORS(app)

@app.route("/")
def index():
    return send_file(os.path.join(BASE_DIR, "index.html"))


@app.route("/api/clean", methods=["POST"])
def clean_endpoint():
    missing  = request.form.get("missing",  "smart")
    outliers = request.form.get("outliers", "cap")
    dupes    = request.form.get("dupes", "true").lower() == "true"
    out_fmt  = request.form.get("out_fmt", "csv")

    try:
        if "file" in request.files:
            f = request.files["file"]
            ext = f.filename.rsplit(".", 1)[-1]
            raw_bytes = f.read()
            df_raw, _ = load_data(raw_bytes, file_ext=ext)

        elif request.form.get("url") or (request.is_json and request.json.get("url")):
            url = request.form.get("url") or request.json.get("url")
            df_raw, _ = load_data(url)

        else:
            return jsonify({"error": "Provide a file or url."}), 400

        cleaned_df, report = clean_dataframe(
            df_raw,
            missing_strategy=missing,
            outlier_method=outliers,
            remove_dups=dupes,
        )

        buf = io.BytesIO()
        if out_fmt == "xlsx":
            with pd.ExcelWriter(buf, engine="openpyxl") as writer:
                cleaned_df.to_excel(writer, index=False)
            mimetype = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            filename = "cleaned_data.xlsx"
        elif out_fmt == "json":
            buf.write(cleaned_df.to_json(orient="records", indent=2).encode())
            mimetype = "application/json"
            filename = "cleaned_data.json"
        else:
            buf.write(cleaned_df.to_csv(index=False).encode())
            mimetype = "text/csv"
            filename = "cleaned_data.csv"

        buf.seek(0)
        response = send_file(buf, mimetype=mimetype,
                             as_attachment=True, download_name=filename)
        response.headers["X-Cleaning-Report"] = json.dumps(report["summary"])
        return response

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/profile", methods=["POST"])
def profile_endpoint():
    try:
        if "file" in request.files:
            f = request.files["file"]
            ext = f.filename.rsplit(".", 1)[-1]
            df_raw, _ = load_data(f.read(), file_ext=ext)
        elif request.form.get("url"):
            df_raw, _ = load_data(request.form["url"])
        else:
            return jsonify({"error": "Provide a file or url."}), 400

        from cleaner import profile_data
        return jsonify(profile_data(df_raw))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    app.run(debug=True, port=5050)
