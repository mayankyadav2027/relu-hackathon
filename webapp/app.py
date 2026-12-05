import csv
from pathlib import Path

from flask import Flask, abort, render_template, request, url_for


app = Flask(__name__)
OUTPUT_DIR = Path(__file__).resolve().parents[1] / "output"

DATASETS = {
    "disney": {
        "name": "Disney cruises",
        "file": "disney_results.csv",
        "description": "Cruise itineraries, destinations, ports and prices.",
    },
    "ingredients": {
        "name": "Ingredients Network companies",
        "file": "ingredients_results.csv",
        "description": "Company profiles, categories and contact details.",
    },
}


def load_csv(dataset_id):
    """Read one known CSV file and return its columns and rows."""
    file_name = DATASETS[dataset_id]["file"]
    csv_path = OUTPUT_DIR / file_name

    if not csv_path.exists():
        raise FileNotFoundError(f"{file_name} has not been created yet.")

    with csv_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        columns = reader.fieldnames or []
        rows = list(reader)

    return columns, rows


@app.route("/")
def home():
    dataset_cards = []

    for dataset_id, details in DATASETS.items():
        try:
            _, rows = load_csv(dataset_id)
            record_count = len(rows)
            error = ""
        except FileNotFoundError as exc:
            record_count = None
            error = str(exc)

        dataset_cards.append({
            "id": dataset_id,
            "name": details["name"],
            "description": details["description"],
            "record_count": record_count,
            "error": error,
            "url": url_for("show_dataset", dataset_id=dataset_id),
        })

    return render_template("home.html", datasets=dataset_cards)


@app.route("/data/<dataset_id>")
def show_dataset(dataset_id):
    if dataset_id not in DATASETS:
        abort(404)

    details = DATASETS[dataset_id]
    search_text = request.args.get("q", "").strip()

    try:
        columns, rows = load_csv(dataset_id)
    except FileNotFoundError as exc:
        return render_template(
            "dataset.html",
            title=details["name"],
            description=details["description"],
            columns=[],
            rows=[],
            search_text=search_text,
            dataset_id=dataset_id,
            error=str(exc),
        ), 503

    if search_text:
        search_lower = search_text.casefold()
        matching_rows = []

        for row in rows:
            for value in row.values():
                if search_lower in (value or "").casefold():
                    matching_rows.append(row)
                    break

        rows = matching_rows

    return render_template(
        "dataset.html",
        title=details["name"],
        description=details["description"],
        columns=columns,
        rows=rows,
        search_text=search_text,
        dataset_id=dataset_id,
        error="",
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
