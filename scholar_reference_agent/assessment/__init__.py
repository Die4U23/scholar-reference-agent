"""Module C. assess_run returns evidence, assessment events and the referenced B snapshot."""

import re
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone

from ..config import has_text
from .contexts import (ContextSource, QuoteSpan, envelope, normalize_fragment, normalize_locator,
                       normalize_record, original_quote, pair, validate_document)
from .authors import AuthorVerifier, author_checks, candidate_signatures
from .semantics import SUPPORT, classify, condition_applies
from .models import LABELS, Model


@dataclass
class Budget:
    requests: int
    model_calls: int

    def __post_init__(self):
        if any(type(n) is not int or n < 0 for n in (self.requests, self.model_calls)):
            raise ValueError("Budget must contain nonnegative integer counts")

    def take_call(self):
        if self.model_calls <= 0:
            raise ValueError("Model budget exhausted")
        self.model_calls -= 1


@dataclass(frozen=True)
class Anchor:
    parent: str
    span: QuoteSpan

    @property
    def quote(self):
        return self.span.exact_text


@dataclass
class Finding:
    anchor: Anchor
    label: str
    text: str
    conditions: tuple[Anchor, ...]


def read_anchor(raw: dict, by_id: dict) -> Anchor:
    if not isinstance(raw, dict) or not has_text(raw.get("fragment_id")):
        raise ValueError("Missing anchor fragment_id")
    parent = by_id.get(raw["fragment_id"])
    if parent is None:
        raise ValueError("Claim references an unread fragment")
    if normalize_locator(raw.get("locator")) != parent["locator"]:
        raise ValueError("Claim locator differs from the read fragment")
    return Anchor(parent["fragment_id"], original_quote(raw.get("quote"), parent["context"]))


ENDORSEMENT = re.compile(
    r"\b(?:endors(?:e[sd]?|ing|ement)|personally|prof(?:essor)?\.?\s+[A-Z]|"
    r"(?:supports?|praises?|recommends?)\s+(?:the\s+)?(?:target|method|work))\b"
    r"|背书|(?:个人|本人|亲自)(?:强烈|公开|明确)?(?:推荐|支持|认可|肯定|赞同)"
    r"|(?:教授|院士|博士|老师|专家|学者|先生|女士).{0,24}(?:推荐|支持|认可|肯定|赞同|盛赞|称赞)"
    r"|以个人(?:身份|名义)", re.I)

# These checks concern the direction of a measurement, independent of its subject area.
MEASUREMENT_DIRECTIONS = (
    (r"低估", r"underestimat\w*|underpredict\w*"),
    (r"高估", r"overestimat\w*|overpredict\w*"),
    (r"降低|下降|减少|更少|更低", r"less|lower|fewer|reduc\w*|decreas\w*|declin\w*"),
    (r"提高|上升|增加|更高|更多", r"more|higher|better|stronger|increas\w*|improv\w*|gain\w*"),
)


def checked_description(raw, fallback, original_label, label, anchor, conditions, parent, aliases):
    """Render only a team-scoped description accompanying an accepted evidence predicate.

    Conditions have their own source anchors. A model label corrected by the predicate
    check cannot reuse the old narrative. Numeric claims must occur in the evidence.
    """
    if label != original_label:
        return fallback
    if isinstance(raw, dict):
        if set(raw) - {"object", "metric", "direction", "conditions"}:
            raise ValueError("Invalid structured finding fields")
        if not all(has_text(raw.get(k)) for k in ("object", "metric", "direction")):
            raise ValueError("Structured finding needs object, metric and direction")
        subject = raw["object"]
        marker = parent["citation_marker"]
        names = [marker, marker.partition("(")[0], *aliases]
        if not any(subject.strip().casefold() == name.strip().casefold() for name in names):
            return fallback
        stated = raw.get("conditions")
        if stated and (not has_text(stated) or not conditions):
            raise ValueError("Finding condition needs a source anchor")
        text = f"{subject} 的{raw['metric']}{raw['direction']}"
        if stated:
            text += f"（{stated}）"
    elif has_text(raw):
        text = raw
    else:
        raise ValueError("Missing finding")
    if ENDORSEMENT.search(text) or not re.search(r"[\u3400-\u9fff]", text):
        return fallback
    evidence = " ".join([anchor.quote, parent["citation_marker"], *(a.quote for a in conditions)])
    # A Chinese description may retain Latin method names or dataset identifiers.
    # Each of those names still needs a source in the verified observation or its setting.
    named_entity = r"(?<![A-Za-z0-9_-])[A-Z][A-Za-z0-9_-]*(?![A-Za-z0-9_-])"
    source_names = " ".join([evidence, *aliases])
    for name in re.findall(named_entity, text):
        if not re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", source_names, re.I):
            return fallback
    numbers = r"(?<![\d.])\d+(?:\.\d+)?(?![\d.])"
    if set(re.findall(numbers, text)) - set(re.findall(numbers, evidence)):
        raise ValueError("Numeric finding is unsupported by the cited anchors")
    for chinese, english in MEASUREMENT_DIRECTIONS:
        if re.search(chinese, text) and not re.search(r"\b(?:" + english + r")\b", anchor.quote, re.I):
            raise ValueError("Measurement direction conflicts with the cited predicate")
    return text


def validate_claims(claims: list, fragments: list[dict], aliases=()) -> list[Finding]:
    by_id = {f["fragment_id"]: f for f in fragments}
    result = []
    if not isinstance(claims, list):
        raise ValueError("Expected a claims array")
    for proposal in claims:
        anchor = read_anchor(proposal, by_id)
        parent = by_id[anchor.parent]
        label = proposal.get("label")
        if label == "work_extension":
            label = "extension"  # Internal proposal alias; v1 exports extension.
        if not isinstance(label, str) or label not in LABELS:
            raise ValueError(f"Unknown citation label: {label}")
        original_label = label
        label, fallback = classify(parent, anchor.span, label, aliases)
        if not isinstance(proposal.get("conditions"), list):
            raise ValueError("Missing claim conditions")
        conditions = []
        for raw in proposal["conditions"]:
            condition = read_anchor(raw, by_id)
            if not condition_applies(by_id[condition.parent], condition.span,
                                     parent, anchor.span, fragments):
                raise ValueError("Condition does not establish the setting of this experiment")
            conditions.append(condition)
        text = checked_description(proposal.get("finding"), fallback, original_label, label,
                                   anchor, conditions, parent, aliases)
        finding = Finding(anchor, label, text, tuple(dict.fromkeys(conditions)))
        if finding not in result:
            result.append(finding)
    return result


def next_section(proposal: dict, claims: list[Finding], sections: list[str]):
    requested = proposal["expand_section"]
    reason = proposal["reason"]
    if requested is not None:
        if requested not in sections or not has_text(reason):
            raise ValueError("Invalid expansion section or reason")
        return requested, reason
    if sections and not any(f.label in SUPPORT for f in claims):
        patterns = (r"results?|evaluat|comparison|结果|评估|比较", r"discussion|analysis|讨论|分析",
                    r"methods?|experiments?|方法|实验")
        def priority(section):
            return next((i for i, pat in enumerate(patterns) if re.search(pat, section, re.I)),
                        len(patterns))
        return min(sections, key=priority), "已读正文缺少实质用途证据，继续核查未读章节。"
    return None, ""


def render_findings(record: dict, findings: list[Finding], occupied: set[str]) -> tuple[list[str], str]:
    """Publish distinct short quotes as v1 fragments; retain every original B paragraph."""
    fragments = record["fragments"]
    parents = {f["fragment_id"]: f for f in fragments}
    ids = {}

    def resolve(anchor: Anchor) -> str:
        if anchor in ids:
            return ids[anchor]
        parent = parents[anchor.parent]
        fid = anchor.parent
        if anchor.quote != parent["quote"]:
            suffix = 1
            while f"{anchor.parent}~{suffix}" in occupied:
                suffix += 1
            fid = f"{anchor.parent}~{suffix}"
            occupied.add(fid)
            fragments.append(dict(parent, fragment_id=fid, quote=anchor.quote))
        ids[anchor] = fid
        return fid

    groups = {}
    for finding in findings:
        groups.setdefault(finding.conditions, []).append(finding)
    sentences = []
    for conditions, group in groups.items():
        qualifiers = [f"{a.quote} [{resolve(a)}]" for a in conditions]
        lead = "在以下实验条件下（" + "，".join(qualifiers) + "），" if qualifiers else ""
        details = [f"{f.text}（[{resolve(f.anchor)}] {f.anchor.quote}）" for f in group]
        sentences.append(lead + "，".join(details) + "。")
    summary = "施引论文作者团队：" + "".join(sentences) if sentences else ""
    return list(ids.values()), summary


@dataclass
class AssessmentRun:
    evidence: dict
    events: dict
    contexts: dict


def assess_run(source: ContextSource, model: Model, budget: Budget, *, max_expansions: int = 1,
               works: dict | None = None, candidates: dict | None = None,
               author_verifier: AuthorVerifier | None = None) -> AssessmentRun:
    """D can supply its remaining budget and A's envelopes for a complete join check."""
    if type(max_expansions) is not int or max_expansions < 0:
        raise ValueError("Invalid per-pair expansion limit")
    run_id = source.run_id
    if not has_text(run_id):
        raise ValueError("Missing run_id")
    records = [normalize_record(raw) for raw in source.records()]
    keys = [pair(record) for record in records]
    if len(set(keys)) != len(keys):
        raise ValueError("Duplicate context pair")
    titles = {}
    signatures = {}
    if works is not None:
        validate_document(works)
        titles = {w["paper"]["work_id"]: w["paper"].get("title") for w in works["items"]}
        if works["run_id"] != run_id or any(target not in titles for target, _ in keys):
            raise ValueError("Context target missing from works for this run")
    if candidates is not None:
        validate_document(candidates)
        if author_verifier is not None:
            signatures = {(c["target_work_id"], c["citing_paper"]["work_id"]):
                          candidate_signatures(c["citing_paper"]) for c in candidates["items"]}
        expected = [(c["target_work_id"], c["citing_paper"]["work_id"]) for c in candidates["items"]]
        if (candidates["run_id"] != run_id or set(expected) != set(keys)
                or len(expected) != len(keys)):
            raise ValueError("Expected one context per candidate in this run")
    events = []
    evidence = []
    final_findings = []
    seen_ids = {f["fragment_id"] for item in records for f in item["fragments"]}
    if len(seen_ids) != sum(len(item["fragments"]) for item in records):
        raise ValueError("Duplicate initial fragment ID")

    for index, record in enumerate(records, start=1):
        key = pair(record)
        evidence_id = f"E{index:03d}"
        visible = record["fragments"]
        versions = {v["version_id"] for v in record["versions"]}
        sections = []
        claims = []
        pending = None
        reason = ""
        expansions = 0

        def log(action, trigger, outcome, detail, refs, cost, requests_used=0):
            events.append({
                "event_id": f"C{len(events) + 1:03d}",
                "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                "stage": "assessment", "target_work_id": key[0], "citing_work_id": key[1],
                "action": action, "trigger": trigger, "outcome": outcome, "detail": detail,
                "artifact_refs": refs, "metrics": {"model_calls_used": cost, "requests_used": requests_used},
                "budget_remaining": {"requests": budget.requests, "model_calls": budget.model_calls},
            })

        gap = ""
        if record["status"] != "located" or not visible:
            gap = record["detail"] or "没有已定位正文。"
        elif budget.model_calls == 0:
            gap = "模型预算已耗尽，本论文对尚未判定。"
        else:
            try:
                index_sections = source.sections(key)
                if isinstance(index_sections, str):
                    raise ValueError("Expected an index of section names")
                sections = list(index_sections)
                if not all(map(has_text, sections)) or len(sections) != len(set(sections)):
                    raise ValueError("Invalid expansion section index")
            except Exception as exc:
                gap = f"无法读取章节索引（{type(exc).__name__}）：{exc}"
                log("list_sections", "读取本对论文的章节索引。", "failed", gap,
                    [f"evidence.json#{evidence_id}"], 0)
        while not gap:
            before = budget.model_calls
            if pending:
                try:
                    extra = [normalize_fragment(f, versions) for f in source.expand(key, pending)]
                    ids = [f["fragment_id"] for f in extra]
                    if (not extra or seen_ids.intersection(ids) or len(set(ids)) != len(ids)
                            or any(f["locator"]["section"] != pending for f in extra)):
                        raise ValueError("Empty expansion, duplicate fragment ID or wrong section")
                except Exception as exc:
                    gap = f"扩读 §{pending} 失败：{exc}"
                    log("expand_context", reason, "failed", gap,
                        [f"contexts.json#{f['fragment_id']}" for f in visible], 0)
                    break
                seen_ids.update(ids)
                visible.extend(extra)
                sections.remove(pending)
                expansions += 1
            action = "expand_context" if pending else "assess"
            trigger = reason if pending else "读取初始定位片段。"
            refs = [f"contexts.json#{f['fragment_id']}" for f in visible]
            budget.take_call()
            try:
                proposal = model.propose(key, deepcopy(visible), tuple(sections))
                aliases = tuple(value for value in (titles.get(key[0]), key[0]) if value)
                # Each proposal adjudicates ALL visible paragraphs, including withdrawals.
                current = validate_claims(proposal["claims"], visible, aliases)
                requested, why = next_section(proposal, current, sections)
            except Exception as exc:
                gap = f"模型调用或证据校验失败（{type(exc).__name__}）：{exc}"
                log(action, trigger, "failed", gap, refs, 1)
                claims = []
                break
            claims = current
            step = f"扩读 §{pending} 并复判" if pending else "完成初判"
            log(action, trigger, "ok", f"{step}。模型预算 {before} → {budget.model_calls}。", refs, 1)
            pending, reason = requested, why
            if pending is None:
                break
            if budget.model_calls == 0:
                gap = f"模型预算已耗尽，尚有未核查章节：{'、'.join(sections)}。"
            elif expansions >= max_expansions:
                gap = f"达到单对扩读上限，尚有未核查章节：{'、'.join(sections)}。"

        labels = list(dict.fromkeys(f.label for f in claims))
        if gap or not labels:
            decision = "unknown"
            gap = gap or "已定位正文，引用用途仍无法确认。"
            log("stop", gap, "stopped", "保留未确认状态。", [f"evidence.json#{evidence_id}"], 0)
        else:
            decision = "included" if SUPPORT.intersection(labels) else "filtered"
        def log_author(name, outcome, detail, requests_used):
            log("resolve_author", f"核验候选署名 {name}。", outcome, detail,
                [f"evidence.json#{evidence_id}"], 0, requests_used=requests_used)

        checks = author_checks(signatures.get(key, []), author_verifier,
                               budget=budget, on_event=log_author)
        evidence.append({
            "evidence_id": evidence_id, "target_work_id": key[0], "citing_work_id": key[1],
            "context_status": record["status"], "fragment_ids": [], "decision": decision,
            "labels": labels, "assessment": gap, "author_checks": checks,
        })
        final_findings.append(claims)
    # Allocate C's short-quote IDs after all B expansions so IDs cannot collide across pairs.
    for item, record, findings in zip(evidence, records, final_findings):
        item["fragment_ids"], summary = render_findings(record, findings, seen_ids)
        item["assessment"] = summary + item["assessment"]
    return AssessmentRun(envelope(run_id, evidence), envelope(run_id, events),
                         envelope(run_id, records))
