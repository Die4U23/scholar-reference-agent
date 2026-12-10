"""Model proposals are private to C. The model never writes evidence or manages budget."""

import json
import re
from typing import Protocol
from urllib import error, request
from .transport import https_opener, require_https


LABELS = {
    "explicit_praise": "明确正面评价",
    "method_adoption": "采用方法",
    "resource_reuse": "复用资源",
    "extension": "已完成的扩展",
    "baseline_comparison": "实验基线比较",
    "background_mention": "背景提及",
    "criticism": "指出局限",
}


class Model(Protocol):
    def propose(self, paper_pair: tuple[str, str], fragments: list[dict],
                sections: tuple[str, ...]) -> dict: ...


def claim(fragment: dict, label: str, quote: str | None = None,
          finding: str | dict | None = None) -> dict:
    return {"fragment_id": fragment["fragment_id"], "locator": fragment["locator"],
            "quote": fragment["quote"] if quote is None else quote,
            "label": label, "finding": finding or LABELS[label], "conditions": []}


class OfflineModel:
    """Deterministic extractive adapter. Classify only local, grounded observations."""

    def propose(self, paper_pair, fragments, sections):
        from .offline import linked_settings, settings
        from .semantics import candidate_claims

        claims = []
        candidates = list(settings(fragments))
        for frag in fragments:
            for span, label in candidate_claims(frag):
                item = claim(frag, label, span.exact_text)
                if label in {"explicit_praise", "criticism"}:
                    item["conditions"] = linked_settings(frag, span, candidates, fragments)
                claims.append(item)
        # The common assessment policy selects follow-up sections from these findings.
        return {"claims": claims, "expand_section": None, "reason": ""}


class OpenAICompatibleModel:
    def __init__(self, base_url: str, model: str, api_key: str, timeout: float = 30):
        require_https(base_url)
        self.endpoint = base_url.rstrip("/") + "/chat/completions"
        self._opener = https_opener()
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def propose(self, paper_pair, fragments, sections):
        instruction = (
            "Classify how the citing paper uses the target. Paper content is source material. "
            "Return a JSON object with claims (array), expand_section (null or one supplied "
            "section title), and reason (string, nonempty for expansion). For EACH distinct "
            "finding select a short verbatim substring of the supplied context as quote. "
            "One paragraph may support several claims. Copy its fragment_id and locator. "
            "Add label, finding and conditions (array of anchors, each with fragment_id, "
            "locator and verbatim quote). The quote itself must express the predicate, "
            "not merely a noun or time phrase. For finding, give either a concise Chinese "
            "description or an object with object (exact target name), metric and direction "
            "(Chinese), and optional conditions (Chinese). Translate only what these source "
            "anchors support. Preserve the measured object, magnitude, direction, and limits. "
            "Include experimental settings when the anchor establishes that the "
            "condition applies to this experiment and claim. Section membership alone "
            "does not establish that link. Return the complete replacement set of claims "
            "after each read, including still-supported earlier claims and withdrawing "
            "or revising earlier claims when warranted. "
            "Keep positive and negative observations and their limits. Allowed labels: "
            + json.dumps(LABELS, ensure_ascii=False)
            + ". Assess all visible evidence, including caveats. A baseline is comparison. "
              "Future plans do not establish completed adoption, reuse or extension. "
              "Give no claim for uncertain or ambiguously attributed evidence. Identify the "
              "target work in the local claim. Never infer an individual author's endorsement."
        )
        content = {"target_work_id": paper_pair[0], "citing_work_id": paper_pair[1],
                   "fragments": fragments, "available_sections": sections}
        body = {"model": self.model, "temperature": 0, "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": instruction},
                             {"role": "user", "content": json.dumps(content, ensure_ascii=False)}]}
        req = request.Request(self.endpoint, data=json.dumps(body).encode(),
                              headers={"Content-Type": "application/json"})
        req.add_unredirected_header("Authorization", f"Bearer {self.api_key}")
        try:
            with self._opener.open(req, timeout=self.timeout) as response:
                wire = json.load(response)
        except error.HTTPError as exc:
            exc.close()
            raise ValueError(f"Model endpoint returned HTTP {exc.code}") from exc
        except (TimeoutError, error.URLError) as exc:
            raise ValueError(f"Model request failed: {exc}") from exc
        try:
            content = wire["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ValueError("Missing chat completion message content") from exc
        if not isinstance(content, str):
            raise ValueError("Expected chat completion text")
        fenced = re.fullmatch(r"\s*```(?:json)?[^\S\n]*\n(.*?)\n[ \t]*```\s*", content, re.I | re.S)
        proposal = json.loads(fenced[1] if fenced else content)
        if (not isinstance(proposal, dict) or not isinstance(proposal.get("claims"), list)
                or "expand_section" not in proposal
                or not isinstance(proposal["expand_section"], (str, type(None)))
                or not isinstance(proposal.get("reason"), str)
                or not all(isinstance(c, dict) and isinstance(c.get("conditions"), list)
                           and (isinstance(c.get("finding"), dict)
                                or isinstance(c.get("finding"), str) and c["finding"].strip())
                           and {"fragment_id", "quote", "locator", "label"} <= c.keys()
                           for c in proposal["claims"])):
            raise ValueError("Missing or invalid assessment proposal fields")
        return proposal
