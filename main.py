from pathlib import Path

from scrapers.disney import scrape_disney
from scrapers.ingredients import scrape_ingredients
from scrapers.utils import write_answers


OUTPUT_DIR = Path(__file__).resolve().parent / "output"


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    try:
        disney = scrape_disney(OUTPUT_DIR)
    except Exception as exc:
        print(f"Disney scrape unavailable: {exc}")
        disney = {
            "answers": {
                "pacific": "N/A",
                "total": "N/A",
                "holiday": "N/A",
                "more_than_2_dates": "N/A",
                "miami_london": "N/A",
            }
        }
    try:
        ingredients = scrape_ingredients(OUTPUT_DIR)
    except Exception as exc:
        print(f"Ingredients scrape unavailable: {exc}")
        ingredients = {
            "answers": {
                "total_ingredients": "N/A",
                "total_finished_products": "N/A",
                "herbs_spices": "N/A",
                "physical_delivery": "N/A",
                "cognitive_health": "N/A",
            }
        }

    write_answers(
        OUTPUT_DIR,
        "disney_answers.txt",
        {
            "Pacific destination cruises": disney["answers"]["pacific"],
            "Total cruises": disney["answers"]["total"],
            "Holiday cruises": disney["answers"]["holiday"],
            "Cruises with more than 2 booking dates": disney["answers"]["more_than_2_dates"],
            "Miami and London departure ports": disney["answers"]["miami_london"],
        },
    )
    write_answers(
        OUTPUT_DIR,
        "ingredients_answers.txt",
        {
            "Total ingredients": ingredients["answers"]["total_ingredients"],
            "Total finished products": ingredients["answers"]["total_finished_products"],
            "Companies with Herbs and Spices": ingredients["answers"]["herbs_spices"],
            "Companies with physical delivery formats": ingredients["answers"]["physical_delivery"],
            "Companies in Cognitive & Mental Health": ingredients["answers"]["cognitive_health"],
        },
    )


if __name__ == "__main__":
    main()
