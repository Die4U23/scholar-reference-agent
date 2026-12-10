"""Resolve an author and shortlist works against public publication lists."""

import calendar
import re
from datetime import date
from html.parser import HTMLParser
from urllib.parse import urlsplit

from .providers import DISCOVERY_FIELDS, OpenAlex, ProviderError


def normalized_words(value: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", value.casefold()))


def normalized_name(value: str) -> str:
    family, separator, given = value.partition(",")
    return normalized_words(f"{given} {family}" if separator else value)


def arxiv_id(value: str) -> str:
    value = re.sub(r"^https?://(?:export\.)?arxiv\.org/(?:abs|pdf)/", "", value)
    return re.sub(r"v\d+$", "", value.removesuffix(".pdf"))


def graph_date_bounds(record: dict) -> tuple[date | None, date | None]:
    publication = record.get("publication_date")
    year = record.get("publication_year")
    if isinstance(publication, str) and not publication.endswith("-01-01"):
        try:
            day = date.fromisoformat(publication)
        except ValueError:
            pass
        else:
            return day, day
    if type(year) is int and 1 <= year <= 9999:
        return date(year, 1, 1), date(year, 12, 31)
    return None, None


def first_public_bounds(record: dict, ids: dict) -> tuple[date | None, date | None]:
    """Bound the earliest known public date using graph dates and preprint months."""
    graph_start, graph_end = graph_date_bounds(record)
    preprint = re.fullmatch(r"(\d{2})(0[1-9]|1[0-2])\.\d{4,5}", ids.get("arxiv", ""))
    if not preprint:
        return graph_start, graph_end
    year, month = 2000 + int(preprint[1]), int(preprint[2])
    month_start = date(year, month, 1)
    month_end = date(year, month, calendar.monthrange(year, month)[1])
    if "doi" not in ids and graph_start == graph_end and graph_start and month_start <= graph_start <= month_end:
        return graph_start, graph_end
    return min(graph_start or month_start, month_start), min(graph_end or month_end, month_end)


class PageText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = False

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden = True

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = False

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def read_publication_pages(client: OpenAlex, scholar: dict, verified: dict):
    pages = verified.get("publication_pages") or [
        {"url": scholar[key], "provider": key}
        for key in ("profile_url", "homepage") if scholar.get(key)
    ]
    available, failures = [], []
    for page in pages:
        url = page["url"]
        if urlsplit(url).scheme not in {"http", "https"} or not urlsplit(url).hostname:
            continue
        try:
            html, observed = client.budget.fetch(page["provider"], url, html=True)
        except ProviderError as error:
            failures.append(str(error))
            continue
        reader = PageText()
        reader.feed(html)
        available.append((f" {normalized_words(' '.join(reader.parts))} ", observed))
    if not available:
        raise ValueError("自动筛选需要可访问的教师发表记录。" + "；".join(failures))
    return available, failures


def supporting_pages(raw: dict, pages: list) -> list[dict]:
    title = normalized_words(raw.get("display_name") or "")
    return [source for content, source in pages if title and f" {title} " in content]


def short_id(value: str | None) -> str:
    return (value or "").rsplit("/", 1)[-1]


def first_author(raw: dict) -> tuple[str, str, str]:
    byline = raw.get("authorships") or []
    first = byline[0] if byline else {}
    author = first.get("author") or {}
    name = first.get("raw_author_name") or author.get("display_name") or ""
    return normalized_name(name), short_id(author.get("id")), short_id(author.get("orcid"))


def institution_match(candidate: dict, names: set[str]) -> bool:
    institutions = (candidate.get("last_known_institutions") or []) + [
        affiliation["institution"] for affiliation in candidate.get("affiliations") or []
        if affiliation.get("institution")
    ]
    return any(
        normalized_words(institution.get("display_name") or "") in names
        for institution in institutions
    )


def resolve_author(payload: dict, scholar: dict, verified: dict, anchor_ids: list[str]):
    name = normalized_name(scholar["name"])
    orcid = short_id(scholar.get("orcid"))
    names = {
        normalized_words(value)
        for value in [scholar.get("affiliation") or "", *verified.get("affiliation_aliases", [])]
        if value
    }
    reviewed = []
    for candidate in payload["results"]:
        displays = [candidate.get("display_name") or "", *(candidate.get("display_name_alternatives") or [])]
        if not candidate.get("id") or not any(normalized_name(value) == name for value in displays):
            continue
        identifier = short_id(candidate["id"])
        registry_hits = anchor_ids.count(identifier)
        institution = institution_match(candidate, names)
        candidate_orcid = short_id(candidate.get("orcid"))
        evidence = f"{identifier}（已核验代表作 {registry_hits} 篇，机构{'匹配' if institution else '线索不足'}）"
        score = (registry_hits, institution)
        if orcid and candidate_orcid != orcid:
            score = (0, False)
            evidence = f"{identifier}（ORCID 未匹配）"
        elif orcid:
            score = (registry_hits + 1, institution)
            evidence = f"{identifier}（ORCID 已匹配，已核验代表作 {registry_hits} 篇）"
        reviewed.append((score, candidate, evidence))

    reviewed.sort(key=lambda item: item[0], reverse=True)
    detail = "、".join(item[2] for item in reviewed)
    if not reviewed or not any(reviewed[0][0]) or (len(reviewed) > 1 and reviewed[0][0] == reviewed[1][0]):
        raise ValueError(f"同名作者缺少唯一的支持证据，请补充 ORCID 或核验论文。{detail}")
    score, author, _ = reviewed[0]
    rule = "结合 ORCID 与署名" if orcid else "结合已核验代表作署名" if score[0] else "结合已提供的机构线索"
    return author, f"选择 {short_id(author['id'])}，{rule}。候选核对：{detail}。", len(reviewed)


def inferred_evidence(raw: dict, first_date: date, references: list[dict]) -> dict:
    abstract = raw.get("abstract_inverted_index") or {}
    positions = sorted((position, word) for word, occurrences in abstract.items() for position in occurrences)
    text = " ".join(word for _, word in positions)
    line = re.search(r"\bwe (?:propose|introduce|present|develop|release)\b[^.!?]+", text, flags=re.I)
    snippet = " ".join(line.group().split()[:20]) if line else ""
    return {
        "publication_year": raw.get("publication_year"),
        "first_public_date": first_date.isoformat(),
        "sources": references,
        "contributions": [f"作者摘要短引：{snippet}"] if snippet else [],
        "selection_reason": "与教师公开发表记录题名一致，图谱首位作者 ID 已核验。按正式发表、开放全文与施引线索筛选。",
        "keywords": [],
    }


def discover_representatives(client: OpenAlex, config: dict, verified: dict):
    scholar = config["scholar"]
    scope = config["scope"]
    name = normalized_name(scholar["name"])
    seed_evidence = verified.get("seeds", {})
    pages, failures = read_publication_pages(client, scholar, verified)
    anchors = {}
    anchor_ids = []
    for identifier, evidence in seed_evidence.items():
        if not identifier.startswith("doi:"):
            continue
        raw, observed = client.get("https://doi.org/" + identifier.removeprefix("doi:"), select=DISCOVERY_FIELDS)
        refs = supporting_pages(raw, pages)
        first, author_id, _ = first_author(raw)
        if refs and first == name:
            anchors[raw["id"]] = (raw, observed, evidence, refs)
            if author_id:
                anchor_ids.append(author_id)
    payload, author_source = client.author_candidates(scholar["name"], short_id(scholar.get("orcid")) or None)
    author, identity_reason, reviewed_count = resolve_author(payload, scholar, verified, anchor_ids)
    author_id = short_id(author["id"])
    author_orcid = short_id(author.get("orcid"))

    works, observed = client.author_works(author_id, scope["start_date"], scope["end_date"])
    records = {raw["id"]: (raw, observed, None, supporting_pages(raw, pages)) for raw in works["results"]}
    records.update(anchors)
    start, end = (date.fromisoformat(scope[key]) for key in ("start_date", "end_date"))
    ranked = []
    excluded = {}
    for raw, found, evidence, refs in records.values():
        first, first_id, first_orcid = first_author(raw)
        if not refs:
            if first == name and first_id == author_id:
                excluded[raw["id"]] = "未在教师发表记录定位到题名"
            continue
        missing_verified_author_id = evidence and not first_id
        if first != name or (first_id != author_id and not missing_verified_author_id):
            continue
        if first_orcid and author_orcid and first_orcid != author_orcid:
            continue
        doi = (raw.get("doi") or "").lower().removeprefix("https://doi.org/")
        published = evidence or raw.get("type") in {"article", "conference-paper"}
        if not doi or doi.startswith("10.48550/arxiv.") or not published:
            continue
        if evidence:
            first_date = date.fromisoformat(evidence["first_public_date"])
            prepared = {**evidence, "sources": [*evidence["sources"], *refs]}
        else:
            preprint = (raw.get("ids") or {}).get("arxiv")
            ids = {"doi": doi, "arxiv": arxiv_id(preprint)} if preprint else {"doi": doi}
            first_date, latest = first_public_bounds(raw, ids)
            if not first_date or first_date != latest:
                continue
            prepared = inferred_evidence(raw, first_date, refs)
        if not start <= first_date <= end:
            continue
        reason = identity_reason.partition("。")[0] + "。该代表作题名见教师发表记录。"
        if missing_verified_author_id:
            reason += "该图谱论文首位作者 ID 缺失，使用已核验 DOI、正式署名与教师发表列表确认。"
        open_pdf = bool(prepared.get("published_pdf")) or any(
            location.get("is_oa") and location.get("pdf_url") for location in raw.get("locations") or []
        )
        priority = (bool(evidence), open_pdf, len(refs), raw.get("cited_by_count") or 0)
        ranked.append((priority, raw, found, prepared, reason))

    ranked.sort(key=lambda item: item[0], reverse=True)
    selected = []
    seen_titles = set()
    for _, raw, found, prepared, reason in ranked:
        title = normalized_words(raw["display_name"])
        if title in seen_titles:
            continue
        seen_titles.add(title)
        if len(selected) < scope["max_representative_works"]:
            selected.append((raw, found, prepared, reason))
    if not selected:
        raise ValueError("自动筛选未找到同时满足身份、正式发表和可核对时间的代表作")
    sources = [author_source, *(source for _, source in pages)]
    notes = {
        "identity_reason": identity_reason,
        "selection_reason": (
            f"图谱与核验锚点共检查 {len(records)} 条，"
            f"符合规则的去重代表作 {len(seen_titles)} 篇，按配置选择 {len(selected)} 篇。"
            + (" 图谱首作者 ID 匹配但教师列表未支持的条目：" +
               "、".join(short_id(url) for url in excluded) + "。" if excluded else "")
            + (" 发表页面读取异常：" + "；".join(failures) if failures else "")
        ),
        "authors_reviewed": reviewed_count,
        "works_reviewed": len(records),
        "works_eligible": len(seen_titles),
    }
    return selected, sources, notes
