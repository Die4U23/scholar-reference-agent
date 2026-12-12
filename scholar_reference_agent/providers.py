"""Anonymous academic graph queries with a shared request budget."""

import json
from datetime import datetime, timezone
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


OPENALEX_WORKS = "https://api.openalex.org/works"
OPENALEX_AUTHORS = "https://api.openalex.org/authors"
OPENALEX_FIELDS = "id,doi,display_name,publication_date,publication_year,ids,authorships,locations"
DISCOVERY_FIELDS = f"{OPENALEX_FIELDS},type,cited_by_count,abstract_inverted_index"
OPENALEX_PAGE_SIZE = 50
SEMANTIC_SCHOLAR_PAPERS = "https://api.semanticscholar.org/graph/v1/paper"
SEMANTIC_SCHOLAR_FIELDS = "title,year,publicationDate,externalIds,openAccessPdf,authors,url"
SEMANTIC_SCHOLAR_PAGE_SIZE = 30


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class ProviderError(ValueError):
    def __init__(self, detail: str, status: int | None = None):
        super().__init__(detail)
        self.status = status


class RequestBudget:
    def __init__(self, max_requests: int):
        self.remaining = max_requests
        self._last_semantic_scholar_request = float("-inf")

    def fetch(self, provider: str, url: str, *, html: bool = False) -> tuple[dict | str, dict]:
        for attempt in range(2):
            if self.remaining == 0:
                raise ProviderError(f"请求预算已耗尽，无法查询 {provider}")
            if provider == "semantic_scholar":
                wait = 1.1 - (monotonic() - self._last_semantic_scholar_request)
                if wait > 0:
                    sleep(wait)
                self._last_semantic_scholar_request = monotonic()
            self.remaining -= 1
            request = Request(url, headers={"Accept": "text/html" if html else "application/json"})
            try:
                with urlopen(request, timeout=20) as response:
                    if html:
                        limit = 2 * 1024 * 1024
                        content = response.read(limit + 1)
                        if len(content) > limit:
                            raise ProviderError(f"{provider} 页面超出证据读取上限，查询 {url}")
                        payload = content.decode(response.headers.get_content_charset() or "utf-8", errors="replace")
                    else:
                        payload = json.load(response)
                if not html and not isinstance(payload, dict):
                    raise ProviderError(f"{provider} 返回的响应不是 JSON 对象，查询 {url}")
                return payload, {"provider": provider, "url": url, "retrieved_at": timestamp()}
            except HTTPError as error:
                delay = error.headers.get("Retry-After", "1")
                retryable = error.code in {429, 500, 502, 503, 504}
                if attempt or not self.remaining or not retryable or not delay.isdecimal() or int(delay) > 5:
                    raise ProviderError(f"{provider} 返回 HTTP {error.code}，查询 {url}", error.code) from error
                sleep(max(1, int(delay)))
            except (URLError, TimeoutError) as error:
                if attempt or not self.remaining:
                    raise ProviderError(f"{provider} 访问失败，查询 {url}，原因 {error}") from error
                sleep(1)
            except (UnicodeError, json.JSONDecodeError) as error:
                raise ProviderError(f"{provider} 返回的响应无法解析，查询 {url}") from error


class OpenAlex:
    def __init__(self, budget: RequestBudget):
        self.budget = budget

    def get(self, work: str = "", **params):
        path = f"/{quote(work, safe=':/')}" if work else ""
        query = urlencode({"select": OPENALEX_FIELDS, **params})
        return self.budget.fetch("openalex", f"{OPENALEX_WORKS}{path}?{query}")

    def author_candidates(self, name: str, orcid: str | None):
        field = "id,display_name,display_name_alternatives,orcid,affiliations,last_known_institutions"
        criteria = {"filter": f"orcid:{orcid}"} if orcid else {"search": name}
        query = urlencode({"per_page": 50, "select": field, **criteria})
        return self.budget.fetch("openalex", f"{OPENALEX_AUTHORS}?{query}")

    def author_works(self, author_id: str, start: str, end: str):
        return self.get(
            filter=f"authorships.author.id:{author_id},from_publication_date:{start},to_publication_date:{end}",
            sort="cited_by_count:desc",
            per_page=100,
            select=DISCOVERY_FIELDS,
        )

    def citations(self, openalex_id: str) -> list:
        rows = []
        for page in range(1, 10_000 // OPENALEX_PAGE_SIZE + 1):
            payload, observed = self.get(
                filter=f"cites:{openalex_id}",
                sort="cited_by_count:desc",
                page=page,
                per_page=OPENALEX_PAGE_SIZE,
            )
            rows.extend((row, observed) for row in payload["results"])
            if len(payload["results"]) < OPENALEX_PAGE_SIZE or page * OPENALEX_PAGE_SIZE >= payload["meta"]["count"]:
                return rows
        raise ProviderError("OpenAlex 基础分页达到 10,000 条上限")


def semantic_scholar_citations(budget: RequestBudget, ids: dict) -> tuple[list, dict, int | None]:
    """Get a bounded first page, with DOI fallback if an arXiv lookup returns 404."""
    identifiers = [f"{key.upper()}:{ids[key]}" for key in ("arxiv", "doi") if key in ids]
    if not identifiers:
        raise ProviderError("代表作缺少 Semantic Scholar 支持的 arXiv ID 或 DOI")
    query = urlencode({"offset": 0, "limit": SEMANTIC_SCHOLAR_PAGE_SIZE, "fields": SEMANTIC_SCHOLAR_FIELDS})
    for index, identifier in enumerate(identifiers):
        url = f"{SEMANTIC_SCHOLAR_PAPERS}/{quote(identifier, safe=':')}/citations?{query}"
        try:
            payload, observed = budget.fetch("semantic_scholar", url)
        except ProviderError as error:
            if error.status != 404 or index == len(identifiers) - 1 or not budget.remaining:
                raise
            continue
        rows = payload.get("data")
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ProviderError(f"Semantic Scholar 响应缺少有效的 data 数组，查询 {url}")
        return rows, observed, payload.get("next")
