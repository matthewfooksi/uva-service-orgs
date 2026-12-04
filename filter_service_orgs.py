import json
import os
import re
import time
from typing import Any, Literal
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

ServiceFocus = Literal[
    "Education & Tutoring",
    "Healthcare & Wellness",
    "Environment & Sustainability",
    "Hunger, Housing & Poverty",
    "Civic Engagement & Advocacy",
    "Animal Welfare",
    "Philanthropy & Fundraising",
    "Other / General Service",
    "Not a Service Organization",
]

PRIMARY_MODEL = "gemini-3.5-flash-lite"
FALLBACK_MODEL = "gemini-3.8-flash"


class ServiceOrgEvaluation(BaseModel):
    is_true_service_org: bool = Field(
        description=(
            "True if a meaningful, recurring part of the organization's mission "
            "serves the public, community members, nonprofits, or charitable causes—"
            "including direct volunteering, pro-bono consulting/technical aid, "
            "sustained philanthropy/fundraising for charitable causes, community "
            "engagement/outreach, or mutual aid (local, national, or global). "
            "False for purely social, Greek, recreational, or career/academic clubs "
            "where service or charity is absent or merely an occasional side event."
        )
    )
    confidence_score: int = Field(
        ge=1, le=10, description="Confidence in the classification from 1 to 10."
    )
    reasoning: str = Field(
        description="Concise one-sentence explanation for manual review."
    )
    clean_description: str = Field(
        description="Clear, concise 2-3 sentence summary of what the organization does."
    )
    founding_year: int | None = Field(
        default=None,
        description="Four-digit founding year if stated; otherwise null.",
    )
    service_focus: ServiceFocus


SYSTEM_INSTRUCTION = """
You evaluate University of Virginia student organizations listed under the Service
category on Hoos Involved. Because clubs self-select categories, filter out
purely social, recreational, or self-serving career clubs while capturing all
genuine service, philanthropy, and community-impact organizations.

Mark is_true_service_org = true when the organization's core or recurring purpose
includes any of the following (whether in Charlottesville, nationally, or globally):
- Direct community service, volunteering, tutoring, mentoring, or healthcare/legal/aid outreach.
- Pro-bono consulting, engineering, design, or capacity-building for nonprofits, social enterprises, or community partners.
- Dedicated philanthropy, awareness, or recurring fundraising for a charitable, medical, or humanitarian cause.
- Structured community engagement, civic education, or public-interest programs that actively benefit community members.

Mark is_true_service_org = false when:
- The club is primarily social, Greek, athletic/recreational, cultural/identity-based, or pre-professional networking/training for its own members, with no sustained external service, pro-bono, or charitable mission.
- Philanthropy or volunteering is mentioned only as an incidental, one-off side activity.
""".strip()


def load_raw_dataset(path: str = "raw_service_orgs.json") -> tuple[str | None, list[dict[str, Any]]]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict):
        return data.get("fetched_at"), data.get("organizations") or []
    if isinstance(data, list):
        return None, data
    raise ValueError("Unsupported format in raw_service_orgs.json")


def load_existing_classifications(
    path: str = "classified_orgs.json", current_fetched_at: str | None = None
) -> dict[str, dict[str, Any]]:
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, dict):
        prev_fetched_at = data.get("source_fetched_at")
        records = data.get("records") or []
        if current_fetched_at and prev_fetched_at != current_fetched_at:
            print(
                f"Detected new fetch ({current_fetched_at} vs {prev_fetched_at}). "
                "Resetting previous classifications for a fresh run."
            )
            return {}
    elif isinstance(data, list):
        if current_fetched_at:
            print("Detected new fetch stamp. Resetting legacy classification cache.")
            return {}
        records = data
    else:
        return {}

    existing: dict[str, dict[str, Any]] = {}
    for item in records:
        if not str(item.get("reasoning", "")).startswith("Classification error:"):
            existing[item["website_key"]] = item
    return existing


def normalize_url(url: str | None) -> str | None:
    if not url:
        return None
    cleaned = str(url).strip()
    if not cleaned or cleaned.lower() in {"none", "n/a", "null", "http://", "https://"}:
        return None
    if not re.match(r"^https?://", cleaned, flags=re.IGNORECASE):
        cleaned = "https://" + cleaned.lstrip("/")
    return cleaned


def merge_deterministic_fields(record: dict[str, Any], raw_org: dict[str, Any]) -> dict[str, Any]:
    """Always preserve deterministic email, founding_year, and https:// URLs from raw data."""
    if raw_org.get("founding_year"):
        record["founding_year"] = raw_org["founding_year"]

    if raw_org.get("email"):
        record["contact_email"] = raw_org["email"]
    else:
        record["contact_email"] = record.get("contact_email")

    raw_links: list[Any] = []
    if raw_org.get("external_website"):
        raw_links.append(raw_org["external_website"])
    raw_links.extend(raw_org.get("social_links") or [])
    if record.get("external_url"):
        raw_links.append(record["external_url"])
    raw_links.extend(record.get("social_links") or [])

    clean_links: list[str] = []
    for link in raw_links:
        norm = normalize_url(link)
        if norm and norm not in clean_links:
            clean_links.append(norm)

    record["external_url"] = clean_links[0] if clean_links else None
    record["social_links"] = clean_links
    return record


def build_org_payload(org: dict[str, Any]) -> str:
    compact = {
        "name": org.get("name"),
        "summary": org.get("summary"),
        "description": org.get("description"),
        "category_names": org.get("category_names"),
        "founding_year": org.get("founding_year"),
    }
    return json.dumps(compact, ensure_ascii=False)


def classify_with_retry(
    client: genai.Client, prompt: str, name: str, max_retries: int = 5
) -> ServiceOrgEvaluation:
    wait_seconds = 2.0
    for attempt in range(1, max_retries + 1):
        model_to_use = PRIMARY_MODEL if attempt % 2 == 1 else FALLBACK_MODEL
        try:
            response = client.models.generate_content(
                model=model_to_use,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    response_schema=ServiceOrgEvaluation,
                    temperature=0.1,
                ),
            )
            return ServiceOrgEvaluation.model_validate_json(response.text or "{}")
        except Exception as exc:
            err_str = str(exc)
            is_transient = any(
                code in err_str for code in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED")
            )
            if not is_transient or attempt == max_retries:
                raise
            print(
                f"  -> Temporary spike on '{name}' (attempt {attempt}/{max_retries}, "
                f"model={model_to_use}). Waiting {wait_seconds:.0f}s..."
            )
            time.sleep(wait_seconds)
            wait_seconds *= 2


def save_outputs(all_results: list[dict[str, Any]], source_fetched_at: str | None) -> None:
    verified = [r for r in all_results if r.get("is_true_service_org")]
    classified_payload = {
        "source_fetched_at": source_fetched_at,
        "records": all_results,
    }
    with open("classified_orgs.json", "w", encoding="utf-8") as f:
        json.dump(classified_payload, f, indent=2, ensure_ascii=False)
    with open("verified_service_orgs.json", "w", encoding="utf-8") as f:
        json.dump(verified, f, indent=2, ensure_ascii=False)


def main() -> None:
    if not os.environ.get("GEMINI_API_KEY"):
        raise RuntimeError("Set GEMINI_API_KEY in your environment before running.")

    fetched_at, orgs = load_raw_dataset("raw_service_orgs.json")
    existing_by_key = load_existing_classifications("classified_orgs.json", fetched_at)

    client = genai.Client()
    all_results: list[dict[str, Any]] = []

    for idx, org in enumerate(orgs, start=1):
        key = org.get("website_key")
        name = org.get("name") or "Unknown"

        if key in existing_by_key:
            merged = merge_deterministic_fields(existing_by_key[key], org)
            all_results.append(merged)
            continue

        prompt = (
            "Evaluate this student organization record and return structured JSON:\n"
            f"{build_org_payload(org)}"
        )

        try:
            parsed = classify_with_retry(client, prompt, name)
            record = {
                "website_key": key,
                "name": name,
                **parsed.model_dump(),
            }
            record = merge_deterministic_fields(record, org)
            status = "SERVICE" if record["is_true_service_org"] else "Non-service"
            print(f"[{idx}/{len(orgs)}] {name} -> {status} ({record['service_focus']})")
        except Exception as exc:
            print(f"[{idx}/{len(orgs)}] Failed on {name} ({key}): {exc}")
            record = merge_deterministic_fields(
                {
                    "website_key": key,
                    "name": name,
                    "is_true_service_org": False,
                    "confidence_score": 1,
                    "reasoning": f"Classification error: {exc}",
                    "clean_description": org.get("summary") or "",
                    "founding_year": org.get("founding_year"),
                    "service_focus": "Not a Service Organization",
                },
                org,
            )

        all_results.append(record)
        save_outputs(all_results, fetched_at)
        time.sleep(1.5)

    save_outputs(all_results, fetched_at)
    verified_count = sum(1 for r in all_results if r.get("is_true_service_org"))
    print(
        f"Done. Total evaluated: {len(all_results)}, "
        f"Verified service orgs: {verified_count}."
    )


if __name__ == "__main__":
    main()