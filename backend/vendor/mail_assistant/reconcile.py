"""Conservative, deterministic reconciliation; the LLM never chooses database IDs."""
import copy
import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from difflib import SequenceMatcher


TIME_FIELDS = ("event_start", "event_end", "registration_deadline", "due_at")


def key(text):
    return re.sub(r"[^\w]+", " ", unicodedata.normalize("NFKC", text).casefold()).strip()


def temporal_signature(item):
    for field in ("event_start", "due_at", "registration_deadline"):
        value = item[field]
        if value["status"] == "confirmed" and value["value"]:
            normalized = value["value"]
            if value.get("precision") == "datetime":
                normalized = datetime.fromisoformat(normalized.replace("Z", "+00:00")).astimezone(timezone.utc).isoformat()
            return field, value.get("precision"), normalized
    return None


def unique(values, identity):
    result = {}
    for value in values:
        result.setdefault(identity(value), value)
    return list(result.values())


def classification(tags):
    return tags or [{"label": "unclassified", "basis": "inferred", "evidence": ""}]


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def review_reasons(item):
    reasons = []
    if any(s["extraction_stale"] for s in item["sources"]):
        reasons.append("stale_extraction")
    if item["possible_related_item_ids"]:
        reasons.append("possible_duplicate")
    if any(item[field]["status"] == "needs_confirmation" for field in TIME_FIELDS):
        reasons.append("uncertain_time")
    if item["change"] in {"update", "cancellation"} and len(item["sources"]) == 1:
        reasons.append("unmatched_change")
    start, end = item["event_start"], item["event_end"]
    if (start["status"] == end["status"] == "confirmed" and start["precision"] == end["precision"]):
        a, b = start["value"], end["value"]
        if start["precision"] == "datetime":
            a, b = (datetime.fromisoformat(v.replace("Z", "+00:00")) for v in (a, b))
        if b < a:
            reasons.append("end_before_start")
    return reasons


def apply_review(item, record=None):
    result = copy.deepcopy(item)
    original = {field: copy.deepcopy(item[field]) for field in TIME_FIELDS}
    review = {"status": "unreviewed", "original_times": original}
    if record:
        result["revision"] = digest([item["revision"], record["id"]])
        if record["action"] != "reset":
            fresh = record["base_revision"] == item["revision"]
            review.update(status="confirmed" if fresh else "stale", reviewed_at=record["reviewed_at"],
                          note=record["note"], corrections=record["corrections"])
            if fresh:
                result.update(copy.deepcopy(record["corrections"]))
    reasons = review_reasons(result)
    if review["status"] == "confirmed":
        reasons = [reason for reason in reasons if reason != "unmatched_change"]
        if reasons:
            review["status"] = "needs_review"
    elif review["status"] == "stale":
        reasons.append("source_changed_since_review")
    result.update(review=review, review_reasons=reasons, needs_confirmation=bool(reasons))
    return result


def build_items(emails, reviews=None):
    observations = []
    for email in emails:
        if not email["extraction"]:
            continue
        for index, item in enumerate(email["extraction"]["items"]):
            observations.append((email, index, item))
    observations.sort(key=lambda row: (
        datetime.fromisoformat(row[0]["sent_at"].replace("Z", "+00:00")), row[0]["id"], row[1]))
    groups, buckets, similarity_buckets = [], {}, {}
    for email, index, item in observations:
        item = copy.deepcopy(item)
        for contact in item["contacts"]:
            contact["source_email_ids"] = [email["id"]]
            contact["source_urls"] = [email["source_url"]] if email["source_url"] else []
        bucket_key = (key(item["title"]), item["kind"], email["sender"].casefold())
        candidates = buckets.get(bucket_key, [])
        signature = temporal_signature(item)
        matches = [g for g in candidates if signature and temporal_signature(g["item"]) == signature]
        same_thread = [g for g in candidates if email["conversation_id"] in g["threads"]]
        if item["change"] in {"update", "cancellation"} and same_thread:
            # Prefer the explicit thread over a coincidentally identical time in another occurrence.
            matches = same_thread if len(same_thread) == 1 else [g for g in matches if g in same_thread]
        elif not signature and item["change"] == "reminder":
            matches = same_thread
        target = matches[0] if len(matches) == 1 else None
        if target is None:
            item_id = hashlib.sha256(f'{email["id"]}:{index}:{bucket_key}'.encode()).hexdigest()[:24]
            target = {"id": item_id, "item": copy.deepcopy(item), "threads": set(), "sources": [],
                      "history": [], "status": "active", "ambiguous": [], "stale": False, "versions": []}
            for other in candidates:
                # Separate occurrences with different dates are legitimate. Only flag a claimed change.
                if item["change"] in {"update", "cancellation"}:
                    target["ambiguous"].append(other["id"])
                    other["ambiguous"].append(target["id"])
            groups.append(target)
            buckets.setdefault(bucket_key, []).append(target)
            # Similarity only suggests review. It must not collapse recurring or unrelated events.
            similarity_key = (signature, item["kind"], email["sender"].casefold())
            for other in similarity_buckets.get(similarity_key, []) if signature else []:
                if (signature == temporal_signature(other["item"])
                        and key(item["title"]) != key(other["item"]["title"])
                        and SequenceMatcher(None, key(item["title"]), key(other["item"]["title"])).ratio() >= .88):
                    target["ambiguous"].append(other["id"])
                    other["ambiguous"].append(target["id"])
            similarity_buckets.setdefault(similarity_key, []).append(target)
        else:
            previous = target["item"]
            incoming = copy.deepcopy(item)
            for field in TIME_FIELDS:
                if incoming[field]["status"] == "not_applicable":
                    incoming[field] = previous[field]
            for field in ("location", "eligibility"):
                if incoming[field] is None:
                    incoming[field] = previous[field]
            for field in ("majors", "topics"):
                incoming[field] = unique(previous[field] + incoming[field], lambda tag: (tag["label"].casefold(), tag["basis"]))
            contact_map = {}
            for contact in previous["contacts"] + incoming["contacts"]:
                identity = (contact["email"].casefold(), contact["role"], contact["contactable"])
                if identity in contact_map:
                    existing = contact_map[identity]
                    for field in ("source_email_ids", "source_urls"):
                        existing[field] = sorted(set(existing[field] + contact[field]))
                else:
                    contact_map[identity] = contact
            incoming["contacts"] = list(contact_map.values())
            target["item"] = incoming
        if item["change"] == "cancellation":
            target["status"] = "cancelled"
        elif item["change"] == "update":
            target["status"] = "updated"
        target["threads"].add(email["conversation_id"])
        target["versions"].append((email["id"], email.get("content_hash", "")))
        target["stale"] |= email["extraction_status"] != "succeeded"
        source = {"email_id": email["id"], "subject": email["subject"],
                  "source_url": email["source_url"], "sent_at": email["sent_at"],
                  "in_inbox": email["in_inbox"], "evidence": item["evidence"],
                  "extraction_stale": email["extraction_status"] != "succeeded"}
        target["sources"].append(source)
        target["history"].append({"email_id": email["id"], "sent_at": email["sent_at"],
                                  "change": item["change"], "change_evidence": item["change_evidence"],
                                  **{field: item[field] for field in TIME_FIELDS}})
    results = []
    for group in groups:
        item = group["item"]
        requires_review = (group["stale"] or bool(group["ambiguous"]) or
                           any(item[field]["status"] == "needs_confirmation" for field in TIME_FIELDS) or
                           (item["change"] in {"update", "cancellation"} and len(group["sources"]) == 1))
        sources = unique(group["sources"], lambda s: s["email_id"])
        item = {**item, "id": group["id"], "status": group["status"],
                "needs_confirmation": requires_review,
                "possible_related_item_ids": sorted(set(group["ambiguous"])),
                "source_url": sources[-1]["source_url"], "sources": sources, "history": group["history"],
                "majors": classification(item["majors"]), "topics": classification(item["topics"])}
        item["revision"] = digest([item, group["versions"]])
        results.append(apply_review(item, (reviews or {}).get(group["id"])))
    return results


def email_view(email, items):
    data = {k: v for k, v in email.items() if k not in {"extraction", "content_hash", "sender", "conversation_id"}}
    extraction = email["extraction"] or {}
    data.update(summary=extraction.get("summary"),
                majors=classification(extraction.get("majors", [])),
                topics=classification(extraction.get("topics", [])),
                # Each original email links to the latest reconciled state of its associated items.
                items=[i for i in items if any(s["email_id"] == email["id"] for s in i["sources"])])
    return data
