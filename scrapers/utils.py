from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable, Mapping

import pandas as pd


def clean_text(value: object) -> str:
    if value is None:
        return ""
    text = re.sub(r"\s+", " ", str(value)).strip()
    return text


def clean_rows(rows: Iterable[Mapping[str, object]], required_fields: Iterable[str]) -> list[dict[str, str]]:
    required = list(required_fields)
    cleaned: list[dict[str, str]] = []
    seen: set[str] = set()

    for row in rows:
        record: dict[str, str] = {}
        for field in required:
            record[field] = clean_text(row.get(field, ""))

        if any(not record[field] for field in required):
            continue

        identity_parts = []
        for field in required:
            identity_parts.append(record[field])
        identity = "|".join(identity_parts).casefold()

        if identity in seen:
            continue
        seen.add(identity)
        cleaned.append(record)

    return cleaned


def write_csv(path: Path, rows: Iterable[Mapping[str, object]], columns: list[str]) -> Path:
    frame = pd.DataFrame(list(rows), columns=columns)
    frame.to_csv(path, index=False, encoding="utf-8")
    return path


def write_answers(path: Path, filename: str, answers: Mapping[str, object]) -> Path:
    output = path / filename
    lines = [f"{question}: {answer}" for question, answer in answers.items()]
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    for line in lines:
        print(line)
    return output
