"""Collect and merge v1.0 citation handoff records for verified seeds."""

import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from .discovery import (
    arxiv_id,
    discover_representatives,
    first_public_bounds,
    graph_date_bounds,
    normalized_name,
    normalized_words,
)
from .providers import OpenAlex, ProviderError, RequestBudget, semantic_scholar_citations, timestamp


VERSION_KINDS = {
    "publishedVersion": "published",
    "acceptedVersion": "accepted_manuscript",
    "submittedVersion": "preprint",
}
ID_PRIORITY = ("doi", "arxiv", "openalex", "s2")


def public_work_ids(doi: str | None, preprint: str | None) -> dict:
    ids = {}
    doi = (doi or "").strip().lower().removeprefix("https://doi.org/")
    if doi.startswith("10.48550/arxiv."):
        preprint = preprint or doi.removeprefix("10.48550/arxiv.")
    elif doi:
        ids["doi"] = doi
    if preprint:
        ids["arxiv"] = arxiv_id(preprint)
    return ids


def canonical_work_id(ids: dict) -> str:
    kind = next(key for key in ID_PRIORITY if key in ids)
    return f"{kind}:{ids[kind]}"


def make_author(authorship: dict) -> dict:
    author = authorship.get("author") or {}
    ids = {
        key: value.rsplit("/", 1)[-1]
        for key, value in {"openalex": author.get("id"), "orcid": author.get("orcid")}.items()
        if value
    }
    affiliations = authorship.get("raw_affiliation_strings") or [
        institution["display_name"] for institution in authorship.get("institutions", [])
    ]
    # Provider affiliation strings sometimes append contact emails.
    affiliations = [
        re.sub(r"(?i)[\s,;]*(?:electronic address|e-?mail(?: address)?)\s*:.*$", "", value)
        for value in affiliations
    ]
    affiliations = [value for value in affiliations if value and "@" not in value]
    return {
        "name": authorship.get("raw_author_name") or author.get("display_name") or "",
        "affiliations": list(dict.fromkeys(affiliations)),
        "ids": ids,
    }


def version(url: str, kind: str, format_name: str) -> dict:
    return {"kind": kind, "url": url, "format": format_name}


def open_versions(record: dict) -> list[dict]:
    versions = []
    for location in record.get("locations") or []:
        url = location.get("pdf_url") or location.get("landing_page_url")
        if location.get("is_oa") and url and urlsplit(url).scheme in {"http", "https"}:
            kind = VERSION_KINDS.get(location.get("version"), "unknown")
            format_name = "pdf" if location.get("pdf_url") else "unknown"
            versions.append(version(url, kind, format_name))
    return versions


def inventory_versions(versions: list[dict]) -> list[dict]:
    ordered = sorted(versions, key=lambda item: (
        item["format"] != "pdf",
        item["kind"] != "published",
    ))
    unique = {}
    for item in ordered:
        unique.setdefault(item["url"], item)
    return [{"version_id": f"V{number:02d}", **item} for number, item in enumerate(unique.values(), 1)]


def make_paper(record: dict, observed_at: str) -> dict:
    provider_ids = record.get("ids") or {}
    ids = public_work_ids(record.get("doi") or provider_ids.get("doi"), provider_ids.get("arxiv"))
    ids["openalex"] = record["id"].rsplit("/", 1)[-1]
    return {
        "work_id": canonical_work_id(ids),
        "title": record.get("display_name") or "",
        "ids": ids,
        "authors": [make_author(item) for item in record.get("authorships") or []],
        "publication_year": record.get("publication_year"),
        "first_public_date": None,
        "versions": open_versions(record),
        "sources": [{"provider": "openalex", "url": record["id"], "retrieved_at": observed_at}],
    }


def make_semantic_scholar_citation(record: dict, observed: dict, use_arxiv: bool) -> tuple:
    external_ids = record.get("externalIds") or {}
    ids = public_work_ids(external_ids.get("DOI"), external_ids.get("ArXiv"))
    ids["s2"] = record["paperId"]
    versions = []
    pdf = (record.get("openAccessPdf") or {}).get("url")
    if pdf and urlsplit(pdf).scheme in {"http", "https"}:
        kind = "preprint" if urlsplit(pdf).netloc in {"arxiv.org", "export.arxiv.org"} else "unknown"
        versions.append(version(pdf, kind, "pdf"))
    preprint = ids.get("arxiv", "")
    if use_arxiv and re.fullmatch(r"(?:\d{4}\.\d{4,5}|[a-zA-Z][\w.-]*/\d{7})", preprint):
        versions.append(version(f"https://arxiv.org/pdf/{preprint}", "preprint", "pdf"))
    authors = [{
        "name": author.get("name") or "",
        "affiliations": [],
        "ids": {"s2": author["authorId"]} if author.get("authorId") else {},
    } for author in record.get("authors") or []]
    paper_url = record.get("url") or f"https://www.semanticscholar.org/paper/{record['paperId']}"
    year = record.get("year")
    paper = {
        "work_id": canonical_work_id(ids),
        "title": record.get("title") or "",
        "ids": ids,
        "authors": authors,
        "publication_year": year,
        "first_public_date": None,
        "versions": versions,
        "sources": [{**observed, "url": paper_url}],
    }
    dates = {"publication_date": record.get("publicationDate"), "publication_year": year}
    return paper, dates, observed


def shared_id(left: dict, right: dict) -> bool:
    return any(left["ids"].get(key) == value for key, value in right["ids"].items())


def same_work(left: dict, right: dict) -> bool:
    if shared_id(left, right):
        return True
    if left["ids"].get("doi") and right["ids"].get("doi"):
        return False
    left_names = [normalized_name(author["name"]) for author in left["authors"]]
    right_names = [normalized_name(author["name"]) for author in right["authors"]]
    left_title = normalized_words(left["title"])
    return (
        bool(left_title)
        and left_title == normalized_words(right["title"])
        and bool(left_names)
        and all(left_names)
        and left_names == right_names
    )


def group_citations(rows: list) -> list:
    groups = []
    for paper, record, citation_source in rows:
        matches = [
            group for group in groups
            if any(shared_id(existing, paper) for existing, _, _ in group)
        ]
        if not matches:
            doi = paper["ids"].get("doi")
            unambiguous = [
                group for group in groups
                if not (doi and any(item["ids"].get("doi") not in (None, doi) for item, _, _ in group))
                and any(same_work(existing, paper) for existing, _, _ in group)
            ]
            if len(unambiguous) == 1:
                matches = unambiguous
        if matches:
            group = matches[0]
            for duplicate in matches[1:]:
                group.extend(duplicate)
                groups.remove(duplicate)
            group.append((paper, record, citation_source))
        else:
            groups.append([(paper, record, citation_source)])
    return groups


def consolidate(group: list) -> dict:
    papers = [paper for paper, _, _ in group]
    best = min(papers, key=lambda paper: (
        "doi" not in paper["ids"], "arxiv" not in paper["ids"],
    ))
    result = {**best, "ids": best["ids"].copy()}
    for key in ID_PRIORITY:
        values = list(dict.fromkeys(paper["ids"][key] for paper in papers if key in paper["ids"]))
        if values:
            primary = result["ids"].setdefault(key, values[0])
            aliases = [value for value in values if value != primary]
            if aliases:
                result["ids"][f"{key}_aliases"] = aliases
    result["work_id"] = canonical_work_id(result["ids"])
    result["sources"] = list({
        (ref["provider"], ref["url"]): ref for paper in papers for ref in paper["sources"]
    }.values())
    result["authors"] = max(papers, key=lambda paper: (
        sum(bool(author["affiliations"]) for author in paper["authors"]),
        len(paper["authors"]),
    ))["authors"]
    result["versions"] = inventory_versions([item for paper in papers for item in paper["versions"]])
    return result


def make_candidates(rows: list, target: dict, scope: dict, keywords: list[str]):
    groups = group_citations(rows)
    candidates = []
    excluded = 0
    supplement_only_count = 0
    target_date = date.fromisoformat(target["first_public_date"])
    scope_start = date.fromisoformat(scope["start_date"])
    scope_end = date.fromisoformat(scope["end_date"])
    for group in groups:
        paper = consolidate(group)
        refs = list({ref["url"]: ref for _, _, ref in group}.values())
        supplement_only = all(ref["provider"] == "semantic_scholar" for ref in refs)
        supplement_only_count += supplement_only
        first_ranges = [first_public_bounds(record, item["ids"]) for item, record, _ in group]
        starts = [start for start, _ in first_ranges if start]
        ends = [end for _, end in first_ranges if end]
        earliest = min(starts, default=None)
        latest = min(ends, default=None)
        observed_ends = [graph_date_bounds(record)[1] for _, record, _ in group]
        latest_version = max((end for end in [*ends, *observed_ends] if end), default=None)
        if (
            not paper["title"]
            or any(same_work(target, item) for item, _, _ in group)
            or (latest_version and latest_version < max(target_date, scope_start))
            or (earliest and earliest > scope_end)
        ):
            excluded += 1
            continue

        paper["first_public_date"] = earliest.isoformat() if earliest and earliest == latest else None
        chronology = "after_target" if earliest and earliest > target_date else "uncertain"
        title = normalized_words(paper["title"])
        relevant = any(term in title for term in keywords)
        has_pdf = any(item["format"] == "pdf" for item in paper["versions"])
        access_rank = 2 if has_pdf else int(bool(paper["versions"]))
        reason = "有开放 PDF 线索" if has_pdf else "有开放入口" if access_rank else "待补查开放全文"
        if relevant:
            reason += "，题名与代表作方向匹配"
        if chronology == "uncertain":
            reason += "，施引日期精度不足或与代表作首次公开时间重叠"
        if supplement_only:
            reason += "，由 Semantic Scholar 补充"
        candidates.append(((access_rank, relevant, chronology == "after_target", supplement_only and relevant), {
            "target_work_id": target["work_id"],
            "citing_paper": paper,
            "citation_sources": refs,
            "chronology": chronology,
            "selection_reason": reason + "。",
        }))

    candidates.sort(key=lambda item: item[0], reverse=True)
    selected = [
        {**candidate, "priority": rank}
        for rank, (_, candidate) in enumerate(candidates[:scope["max_candidates_per_work"]], 1)
    ]
    return selected, {
        "retrieved_count": len(rows),
        "unique_count": len(groups),
        "excluded_count": excluded,
        "semantic_scholar_only_unique_count": supplement_only_count,
        "semantic_scholar_only_selected_count": sum(
            all(ref["provider"] == "semantic_scholar" for ref in candidate["citation_sources"])
            for candidate in selected
        ),
    }


def collect_supplement(budget: RequestBudget, paper: dict, use_arxiv: bool) -> tuple[list, dict]:
    if not budget.remaining:
        return [], {
            "outcome": "skipped",
            "detail": "请求预算已耗尽，使用 OpenAlex 结果。",
            "metrics": {"fetched_count": 0},
        }
    try:
        rows, observed, next_offset = semantic_scholar_citations(budget, paper["ids"])
    except ProviderError as error:
        return [], {
            "outcome": "failed",
            "detail": f"补查未完成，使用 OpenAlex 结果。{error}",
            "metrics": {"fetched_count": 0},
        }
    citations = [
        make_semantic_scholar_citation(row["citingPaper"], observed, use_arxiv)
        for row in rows
        if isinstance(row.get("citingPaper"), dict) and row["citingPaper"].get("paperId")
    ]
    paging = f"下页 offset 为 {next_offset}，本轮仅取首批。" if next_offset is not None else "该响应未提供下一页。"
    return citations, {
        "outcome": "ok",
        "detail": f"响应 {len(rows)} 条，可识别 {len(citations)} 条。{paging} 查询 {observed['url']}",
        "metrics": {"fetched_count": len(rows)},
    }


def collect(config: dict, verified: dict, output: Path) -> dict:
    scope = config["scope"]
    seeds = config.get("seed_works", [])[:scope["max_representative_works"]]
    scholar = config["scholar"]["name"]
    if "openalex" not in scope["sources"]:
        raise ValueError("当前检索入口要求 scope.sources 包含 openalex")
    seed_evidence = verified.get("seeds", {})
    if any(seed not in seed_evidence for seed in seeds):
        raise ValueError("提供的 seed_works 必须来自已核验清单")
    if normalized_name(scholar) != normalized_name(verified["scholar_name"]):
        raise ValueError("调研学者与代表作消歧档案不一致")
    if len(seeds) != len(set(seeds)):
        raise ValueError("seed_works 包含重复代表作")
    if output.exists():
        raise ValueError(f"输出目录已存在，请使用新的运行目录：{output}")

    run_header = {"schema_version": "1.0", "run_id": output.name}
    budget = RequestBudget(scope["max_requests"])
    client = OpenAlex(budget)
    works, candidates, events, primary_results = [], [], [], []

    def log(target_id: str | None, action: str, trigger: str, outcome: str, detail: str, metrics: dict):
        refs = [f"works.json#{target_id}", f"candidates.json#{target_id}"] if target_id else ["works.json"]
        events.append({
            "event_id": f"A{len(events) + 1:03d}",
            "timestamp": timestamp(),
            "stage": "search",
            "target_work_id": target_id,
            "citing_work_id": None,
            "action": action,
            "trigger": trigger,
            "outcome": outcome,
            "detail": detail,
            "artifact_refs": refs,
            "metrics": metrics,
            "budget_remaining": {"requests": budget.remaining, "model_calls": scope["max_model_calls"]},
        })

    identity_sources = verified.get("identity_sources", [])
    if seeds:
        selected = []
        for seed in seeds:
            raw, observed = client.get("https://doi.org/" + seed.removeprefix("doi:"))
            paper = make_paper(raw, observed["retrieved_at"])
            if not paper["authors"] or (
                paper["work_id"], normalized_name(paper["authors"][0]["name"])
            ) != (seed, normalized_name(scholar)):
                raise ValueError(f"OpenAlex 记录与已核验的 DOI 或首位作者不一致：{seed}")
            reason = "已核对教师主页及官方名录所列代表作，再用正式 DOI 与图谱首位作者交叉确认。"
            selected.append((raw, observed, seed_evidence[seed], reason))
    else:
        selected, observed_sources, notes = discover_representatives(client, config, verified)
        identity_sources = [*identity_sources, *observed_sources]
        log(None, "resolve_author", "未指定代表作", "ok", notes["identity_reason"],
            {"authors_reviewed": notes["authors_reviewed"]})
        log(None, "representatives_selected", "已完成作者消歧", "ok", notes["selection_reason"], {
            "works_reviewed": notes["works_reviewed"],
            "works_eligible": notes["works_eligible"],
            "works_selected": len(selected),
        })

    for raw, observed, evidence, identity_reason in selected:
        paper = make_paper(raw, observed["retrieved_at"])
        paper["publication_year"] = evidence["publication_year"]
        paper["first_public_date"] = evidence["first_public_date"]
        paper["sources"].extend(evidence["sources"])
        versions = paper["versions"]
        if evidence.get("published_pdf"):
            versions = [version(evidence["published_pdf"], "published", "pdf"), *versions]
        paper["versions"] = inventory_versions(versions)
        works.append({
            "paper": paper,
            "contributions": evidence["contributions"],
            "selection_reason": evidence["selection_reason"],
            "identity_sources": identity_sources,
            "identity_reason": identity_reason,
        })
        primary_results.append((paper, evidence["keywords"], client.citations(paper["ids"]["openalex"])))

    # Finish the primary queries for all seeds before spending budget on supplements.
    use_s2 = "semantic_scholar" in scope["sources"]
    for paper, keywords, openalex_rows in primary_results:
        rows = [
            (make_paper(record, observed["retrieved_at"]), record, observed)
            for record, observed in openalex_rows
        ]
        supplement = []
        if use_s2:
            supplement, event = collect_supplement(budget, paper, "arxiv" in scope["sources"])
            log(paper["work_id"], "semantic_scholar_supplement", "OpenAlex 主检索已完成", **event)
        rows.extend(supplement)
        selected, metrics = make_candidates(rows, paper, scope, keywords)
        candidates.extend(selected)
        metrics["openalex_retrieved_count"] = len(openalex_rows)
        metrics["semantic_scholar_retrieved_count"] = len(supplement)
        log(paper["work_id"], "retrieval_finished", "已确认代表作", "ok",
            f"取得 OpenAlex 记录 {len(openalex_rows)} 条、Semantic Scholar 记录 {len(supplement)} 条，"
            f"合并与筛选后输出 {len(selected)} 篇候选。", metrics)
    output.mkdir(parents=True)
    outputs = {
        "works.json": {**run_header, "items": works},
        "candidates.json": {**run_header, "items": candidates},
        "process.json": {**run_header, "items": events},
        "input.json": {**config, **run_header},
    }
    for filename, content in outputs.items():
        (output / filename).write_text(
            json.dumps(content, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    return {"works": len(works), "candidates": len(candidates), "requests": scope["max_requests"] - budget.remaining}
