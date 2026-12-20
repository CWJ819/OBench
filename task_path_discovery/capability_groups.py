"""Human-curated capability groups and lightweight lexical lookup."""

import re


def sync(db, describe):
    groups = db.setdefault("capability_groups", {})
    linked = {member for group in groups.values() for member in group["members"]}
    for key, record in {**db["leads"], **db["capabilities"]}.items():
        if key not in linked:
            groups[f"A-{key}"] = {"description": describe(record)["capability"], "members": [key]}
    return groups


def group_status(group, facts, leads):
    if any(key in facts and facts[key]["verdict"] == "yes" for key in group["members"]):
        return "verified"
    if any(key in leads and key not in facts for key in group["members"]):
        return "unverified"
    return "negative"


def goal_context(groups, facts, leads):
    result = {"verified_capabilities": [], "unverified_capability_hints": []}
    for group in groups.values():
        status = group_status(group, facts, leads)
        if status == "verified":
            result["verified_capabilities"].append(group["description"])
        elif status == "unverified":
            result["unverified_capability_hints"].append(group["description"])
    return result


def terms(text):
    tokens = set(re.findall(r"[a-z0-9]+", text.casefold()))
    for run in re.findall(r"[\u3400-\u9fff]+", text):
        tokens.update(run[index:index + 2] for index in range(len(run) - 1))
    return tokens


def search(query, groups, records, describe, limit=6):
    wanted = terms(query)
    scored = []
    for key, group in groups.items():
        descriptions = [group["description"]] + [
            describe(records[member])["capability"] for member in group["members"] if member in records]
        score = 0.0
        for description in descriptions:
            tokens = terms(description)
            if tokens & wanted:
                score = max(score, len(tokens & wanted) / len(tokens | wanted))
        if score:
            scored.append((-score, key))
    return [key for _, key in sorted(scored)[:limit]]


def add_observation(db, key, row, group_id, describe):
    facts, leads, groups = (db[name] for name in ("capabilities", "leads", "capability_groups"))
    if group_id is not None:
        members = groups[group_id]["members"]
        records = {**leads, **facts}
        key = next((member for member in members
                    if member in records and describe(records[member])["app"] == row["app"]), key)
        if key not in members:
            members.append(key)
    if key in facts:
        sources = facts[key].setdefault("observations", [])
    else:
        sources = leads.setdefault(key, {**row, "sources": []})["sources"]
    for source in row["sources"]:
        if source not in sources:
            sources.append(source)
    sync(db, describe)
