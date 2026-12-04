from datetime import datetime, timezone
import json
import re
import time
from typing import Any
import requests

SEARCH_URL = "https://virginia.campuslabs.com/engage/api/discovery/search/organizations"
ORG_BASE_URL = "https://virginia.campuslabs.com/engage/api/discovery/organization"
SERVICE_CATEGORY_ID = "19349"
YEAR_RE = re.compile(r"\b(18\d{2}|19\d{2}|20[0-2]\d)\b")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def normalize_url(url: str | None) -> str | None:
    if not url:
        return None
    cleaned = str(url).strip()
    if not cleaned or cleaned.lower() in {"none", "n/a", "null", "http://", "https://"}:
        return None
    if not re.match(r"^https?://", cleaned, flags=re.IGNORECASE):
        cleaned = "https://" + cleaned.lstrip("/")
    return cleaned


def extract_founding_year(items: list[dict[str, Any]], fallback_text: str = "") -> int | None:
    for item in items:
        q_text = str(item.get("questionText") or "").lower()
        if (
            "founded" in q_text
            or "established" in q_text
            or ("year" in q_text and "organization" in q_text)
        ):
            candidates: list[str] = []
            if item.get("freeText"):
                candidates.append(str(item["freeText"]))
            for opt in item.get("options") or []:
                if isinstance(opt, dict):
                    for k in ("label", "text", "value"):
                        if opt.get(k):
                            candidates.append(str(opt[k]))
            for blob in candidates:
                m = YEAR_RE.search(blob)
                if m:
                    yr = int(m.group(1))
                    if 1819 <= yr <= 2026:
                        return yr

    m = re.search(
        r"(?:founded|established|est\.?|since|chartered)\s*(?:in\s*)?(18\d{2}|19\d{2}|20[0-2]\d)",
        fallback_text,
        flags=re.IGNORECASE,
    )
    if m:
        yr = int(m.group(1))
        if 1819 <= yr <= 2026:
            return yr
    return None


def extract_email(detail: dict[str, Any], fallback_text: str = "") -> str | None:
    if detail.get("email") and str(detail["email"]).strip():
        return str(detail["email"]).strip()

    contact_info = detail.get("contactInfo")
    if isinstance(contact_info, list):
        for entry in contact_info:
            if isinstance(entry, dict) and entry.get("email"):
                return str(entry["email"]).strip()
    elif isinstance(contact_info, dict) and contact_info.get("email"):
        return str(contact_info["email"]).strip()

    m = EMAIL_RE.search(fallback_text)
    return m.group(0) if m else None


def extract_links(detail: dict[str, Any]) -> tuple[str | None, list[str]]:
    social_media = detail.get("socialMedia") or {}
    raw_links: list[Any] = []

    if isinstance(social_media, dict):
        if social_media.get("ExternalWebsite"):
            raw_links.append(social_media["ExternalWebsite"])
        for k, v in social_media.items():
            if k != "ExternalWebsite" and v:
                raw_links.append(v)

    clean_links: list[str] = []
    for link in raw_links:
        norm = normalize_url(link)
        if norm and norm not in clean_links:
            clean_links.append(norm)

    primary = clean_links[0] if clean_links else None
    return primary, clean_links


def fetch_all_service_stubs(session: requests.Session) -> list[dict[str, Any]]:
    stubs: list[dict[str, Any]] = []
    skip = 0
    top = 100

    while True:
        params = {
            "orderBy[0]": "UpperName asc",
            "top": top,
            "filter": f"CategoryIds/any(c: c eq '{SERVICE_CATEGORY_ID}')",
            "query": "",
            "skip": skip,
        }
        resp = session.get(SEARCH_URL, params=params, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        batch = data.get("value") or []
        if not batch:
            break
        stubs.extend(batch)
        if len(batch) < top:
            break
        skip += top
        time.sleep(0.2)

    return stubs


def main() -> None:
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0"})

    stubs = fetch_all_service_stubs(session)
    print(f"Found {len(stubs)} organizations in Service category ({SERVICE_CATEGORY_ID}).")

    enriched_orgs: list[dict[str, Any]] = []

    for idx, stub in enumerate(stubs, start=1):
        key = stub.get("WebsiteKey")
        org_id = stub.get("Id")
        name = stub.get("Name") or "Unknown"

        detail: dict[str, Any] = {}
        if key:
            try:
                r = session.get(f"{ORG_BASE_URL}/bykey/{key}", timeout=20)
                if r.status_code == 200:
                    detail = r.json()
                    org_id = detail.get("id") or org_id
            except Exception as exc:
                print(f"[{idx}/{len(stubs)}] Warning fetching detail for {key}: {exc}")

        additional_items: list[dict[str, Any]] = []
        if org_id:
            try:
                r_add = session.get(f"{ORG_BASE_URL}/{org_id}/additionalFields", timeout=20)
                if r_add.status_code == 200:
                    add_payload = r_add.json()
                    if isinstance(add_payload, dict):
                        additional_items = add_payload.get("items") or []
            except Exception as exc:
                print(f"[{idx}/{len(stubs)}] Warning fetching additionalFields for {org_id}: {exc}")

        summary = detail.get("summary") or stub.get("Summary") or ""
        description = detail.get("description") or stub.get("Description") or ""
        combined_text = f"{summary} {description}"

        email = extract_email(detail, combined_text)
        external_website, social_links = extract_links(detail)
        founding_year = extract_founding_year(additional_items, combined_text)

        detail["additional_fields"] = additional_items

        enriched_orgs.append(
            {
                "id": org_id,
                "website_key": key,
                "name": detail.get("name") or name,
                "summary": summary,
                "description": description,
                "category_names": stub.get("CategoryNames") or [],
                "email": email,
                "external_website": external_website,
                "social_links": social_links,
                "founding_year": founding_year,
                "social_media": detail.get("socialMedia") or {},
                "profile_picture": detail.get("profilePicture") or stub.get("ProfilePicture"),
                "raw_detail": detail,
            }
        )

        if idx % 25 == 0 or idx == len(stubs):
            print(f"Fetched {idx}/{len(stubs)} organizations...")
        time.sleep(0.15)

    fetched_at = datetime.now(timezone.utc).isoformat()
    payload = {
        "fetched_at": fetched_at,
        "organizations": enriched_orgs,
    }
    with open("raw_service_orgs.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    emails_cnt = sum(1 for o in enriched_orgs if o.get("email"))
    years_cnt = sum(1 for o in enriched_orgs if o.get("founding_year"))
    urls_cnt = sum(1 for o in enriched_orgs if o.get("external_website"))
    print(
        f"Saved raw_service_orgs.json ({len(enriched_orgs)} orgs, fetched_at={fetched_at}) -> "
        f"Emails: {emails_cnt}, Founding Years: {years_cnt}, Websites: {urls_cnt}"
    )


if __name__ == "__main__":
    main()