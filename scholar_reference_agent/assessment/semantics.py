"""Validate a proposal against its exact text, grammatical scope, target and stance."""

import re
from dataclasses import dataclass

from .contexts import QuoteSpan

SUPPORT = {"explicit_praise", "method_adoption", "resource_reuse", "extension"}
DESCRIPTIONS = {"baseline_comparison": "将目标工作用于对比", "background_mention": "提及目标工作",
                "explicit_praise": "报告了正面评价", "criticism": "指出了局限",
                "method_adoption": "采用了目标方法", "resource_reuse": "复用了目标资源",
                "extension": "完成了对目标工作的扩展"}


def words(pattern):
    return re.compile(r"\b(?:" + pattern + r")\b", re.I)


# Vocabularies identify predicates, not subjects or final labels. Attribution,
# semantic role, scope and quote coverage are checked independently below.
BASELINE = words(r"(?:as (?:an? |the )?(?:baseline|comparator)|baselines?|"
                 r"(?:models|methods|systems) included in the experiment were|"
                 r"compar(?:e[ds]?|ing) (?:against|with|to))")
ACTION = words(r"use[ds]?|using|reus(?:e[ds]?|ing)|adopt(?:s|ed|ing)?|appl(?:y|ies|ied)|"
               r"integrat(?:e[ds]?|ing)|incorporat(?:e[ds]?|ing)|extend(?:s|ed|ing)?|"
               r"expand(?:s|ed|ing)?|build(?:s)? on|built on|train(?:ed)? on|evaluat(?:e[ds]?|ing) on")
EXTEND = words(r"extend\w*|expand\w*|builds? on|built on")
REUSE = words(r"(?:re)?use[ds]?|(?:re)?using|train(?:ed)? on|evaluat(?:e[ds]?|ing) on")
ADVANTAGE = words(r"outperform(?:s|ed)?|surpass(?:es|ed)?|beat(?:s|en)?")
POSITIVE = words(r"excellent|outstanding|superior|effective|informative|accurat(?:e|ely)|"
                 r"(?:more|highly) (?:coherent|precise|robust)|stable|robust|reliable|"
                 r"strong(?:er)?|cleanest|better|(?:high|higher|greater|improved) (?:accuracy|precision|quality)|"
                 r"(?:less|lower|reduced) (?:noise|error)|(?:reduc\w*|lower\w*) (?:the )?(?:noise|error)|"
                 r"improv(?:e[ds]?|ements?)|outperform(?:s|ed)?|surpass(?:es|ed)?|beat(?:s|en)?")
NEGATIVE = words(r"inferior|worse|poor(?:ly)?|underperform\w*|struggl\w*|fail\w*|inaccurat\w*|"
                 r"conflat\w*|underestimat\w*|overestimat\w*|overlook\w*|miss(?:es|ed)?|"
                 r"limitation[s]?|noisy|higher (?:error|noise)|lower (?:accuracy|precision)|"
                 r"less (?:informative|accurate|effective|coherent)|outperformed|surpassed|beaten")
MENTION = words(r"cit(?:e[ds]?|ing)|mention\w*|discuss\w*|introduc\w*|address\w*|propos\w*|"
                r"describ\w*|review\w*|stud(?:y|ies|ied)")
NEGATE = words(r"never|without|not|(?:did|do|does|was|were|is|are|have|has|had)n[’']t|"
               r"(?:declin\w*|refus\w*) to|(?:decid\w*|opt\w*) against|refrain\w* from|no use of")
FUTURE = words(r"could|may|might|would|will|shall|potentially|(?:next|upcoming) (?:release|version|year)|"
               r"(?:aim|intend|plan|hope|propose)\w* to|(?:expected|slated|scheduled|intended) to|future (?:work|research)")
REPORTED = words(r"disput\w*|challeng\w*|refut\w*|question\w*|doubt\w*|reject\w*|"
                 r"according to|(?:others?|prior work|previous studies|they) (?:claim|report|assert)\w*|"
                 r"claim(?:s|ed)? that|is claimed to")
THIRD_PARTY_REPORT = re.compile(r"\b(?P<subject>\w+|et al\.)\s+(?:has |have )?"
                                r"(?:reports?|reported|states?|stated|argues?|argued|asserts?|asserted)"
                                r"\s+that\b", re.I)
SENTENCES = re.compile(r"(?<!et al)(?<!e\.g)(?<!i\.e)(?<!Fig)[.!?](?=\s|$)|\n\s*\n|•|"
                       r"(?<=\))\s+(?=The |We |[A-Z][\w-]+[’']s )")
CLAUSES = re.compile(r"\s*;\s*|,\s+(?:which|whose|who)\s+|,?\s+(?:but|whereas|while|so(?: that)?|although|however)\s+|"
                     r",?\s+and\s+(?=(?:we|they|our|future|in future|will|could|may|might|would|"
                     r"aim|plan|intend|did not|do not|(?:re)?use[ds]?|adopt(?:s|ed)?|extend(?:ed|s)?)\b)", re.I)
PRONOUN = re.compile(r"^\s*(?:it|this (?:method|approach|model)|the model)\b", re.I)
EXPERIMENT = words(r"(?:(?:another|other|separate|different|second|first|next|unrelated) "
                   r"(?:experiment|evaluation|analysis|trial|task|study)|"
                   r"(?:experiment|trial|study|task) (?:\d+|[a-z](?=[.:, ])))")
COLLECTIVE = words(r"throughout this (?:study|experiment|trial)|(?:every|each|all) (?:models?|methods?|systems?|measurements?|experiments?|trials?)|"
                   r"(?:models|methods|systems) (?:\([^)]*\) )?(?:which|that)|(?:across|among) (?:all|the) models")
TRIAL_ID = words(r"(?:experiment|trial|study|task)\s+(?:\d+|[A-Z])")


def names_for(frag, aliases):
    marker = frag["citation_marker"].strip()
    names = {marker, *aliases}
    annotated = re.fullmatch(r"([^()]+?)\s+(\([^()]+\))", marker)
    if annotated:
        names.update(annotated.groups())
    for name in tuple(names):
        if ":" in name and not name.lower().startswith(("doi:", "openalex:", "arxiv:", "s2:", "http:", "https:")):
            names.add(name.split(":", 1)[0])
    forms = [re.escape(name.strip()).replace(r"\-", r"[-‐‑ ]?").replace(r"\ ", r"\s+")
             for name in sorted(names, key=len, reverse=True) if name.strip()]
    return re.compile(r"(?<!\w)(?:" + "|".join(forms) + r")(?!\w)", re.I)


@dataclass(frozen=True)
class Clause:
    begin: int
    end: int
    sentence: int
    sentence_end: int


def _ranges(text, begin, end, separator):
    for separator_match in separator.finditer(text, begin, end):
        if begin < separator_match.start():
            yield begin, separator_match.start()
        begin = separator_match.end()
    if begin < end:
        yield begin, end


def _clauses(text):
    rows = []
    for start, end in _ranges(text, 0, len(text), SENTENCES):
        # Fronted concessions end before the main clause's subject.
        concession = re.match(r"\s*(?:while|although|whereas|though)\b[^,;]*,\s*", text[start:end], re.I)
        segments = [(start, end)] if not concession else [(start, start+concession.end()),
                                                          (start+concession.end(), end)]
        for a, b in segments:
            for left, right in _ranges(text, a, b, CLAUSES):
                if text[left:right].strip():
                    rows.append(Clause(left, right, start, end))
    return rows


def _unique_antecedent(text, names):
    if not names.search(text):
        return False
    # A corpus following "on" is not another method. Explicit competitors,
    # comparable noun phrases and other named systems preclude pronoun resolution.
    remainder = names.sub("", text)
    remainder = re.sub(r"\bon\s+(?:the\s+)?(?:[A-Z][\w-]*\s*)+(?:dataset|corpus|benchmark)?", "", remainder)
    return not re.search(r"\b(?:with|against|versus|alongside)\s+\w|"
                         r"\b(?!(?:We|The|Our|This|After|Using|Having|For|Following)\b)[A-Z][\w-]*", remainder)


def _subject_frame(prefix, target, antecedent):
    """Text between target subject and cue; None means the cue modifies a different entity."""
    hits = list(target.finditer(prefix))
    if hits:
        bridge = prefix[hits[-1].end():]
    else:
        subject = PRONOUN.match(prefix)
        if not subject or not _unique_antecedent(antecedent, target):
            return None
        bridge = prefix[subject.end():]
    if re.search(r"[,;•()]|\b(?:who|whose|which|rather than|than|unlike|instead|versus|compared|"
                 r"inferior|worse|by|despite|although|whereas)\b", bridge, re.I):
        return None
    if re.search(r"\b[A-Z][\w-]*", bridge) or len(bridge.split()) > 14:
        return None
    return bridge


def _evaluation_at(label, text, cue, names, antecedent, inherited_subject):
    prefix = text[:cue.start()]
    frame = _subject_frame(prefix, names, antecedent)
    if frame is None:
        # Two observations can share the same subject across coordinated verb
        # phrases, including when the short quote covers only the second one.
        continuation = re.search(r",?\s+and\s+(?:also\s+)?(?:contain(?:ed|s)?|"
                                 r"show(?:ed|s)?|achieve[ds]?|produce[ds]?|had|has)\s+$", prefix, re.I)
        if continuation and _subject_frame(prefix[:continuation.start()], names, antecedent) is not None:
            frame = prefix[continuation.end():]
    # Subject elision in a coordinated predicate ("Target was precise, but
    # occasionally missed ..."). Inheritance never crosses a sentence break.
    if frame is None and inherited_subject and not names.search(prefix):
        if re.fullmatch(r"\s*(?:(?:and|also|occasionally|sometimes|often|still|significantly|systematically|consistently)\s+)*",
                        prefix, re.I):
            frame = ""
    passive_loss = ADVANTAGE.fullmatch(cue[0]) and re.search(r"\b(?:was|were|is|are|been)\s+(?:\w+ly\s+)?$", prefix, re.I)
    if frame is not None:
        if passive_loss:
            return label == "criticism"
        if (NEGATE.search(frame) or FUTURE.search(frame)
                or re.search(r"\b(?:less|poorly)\s*$", frame, re.I)):
            return False
        if label == "explicit_praise":
            if NEGATIVE.search(frame):
                return False
            # An adjective immediately qualifying a different named system is
            # not a predicate of the earlier target.
            modifier_object = re.match(r"\s+([A-Z][\w-]*)\b", text[cue.end():])
            if modifier_object and not names.fullmatch(modifier_object[1]):
                return False
        if label == "criticism" and ADVANTAGE.fullmatch(cue[0]):
            return False
        return True
    # Judgments whose target is the object, e.g. "strong results obtained by Target".
    suffix = text[cue.end():]
    attribution = re.match(r"(?:[\w -]{0,45}?)\b(?:produced|achieved|obtained) by\s+", suffix, re.I)
    if label == "explicit_praise" and attribution and names.match(suffix, attribution.end()):
        return True
    # The object of "A outperformed B" is the disadvantaged method.
    return bool(label == "criticism" and ADVANTAGE.fullmatch(cue[0]) and names.match(suffix.lstrip()))


def _action_object(text, cue, names, antecedent):
    after = text[cue.end():].lstrip()
    after = re.sub(r"^(?:(?:the|a|an)\s+)?(?:(?:method|model|benchmark|dataset|"
                   r"data|questions|resources?|code|protocol)\s+(?:from|of|in|by)\s+)?", "", after, flags=re.I)
    if names.match(after):
        return True
    noun = re.match(r"(?:method|model|benchmark|dataset|resource|approach)\s+", after, re.I)
    if noun and names.match(after, noun.end()):
        return True
    before = text[:cue.start()]
    if any(re.fullmatch(r"(?:[’']s\s+\w+)?\s+(?:is|was|were|has been|had been|"
                        r"was not|is not)\s*", before[m.end():], re.I) for m in names.finditer(before)):
        return True
    if re.match(r"(?:it|its|this (?:method|model|dataset)|the same (?:method|dataset))\b", after, re.I):
        return _unique_antecedent(antecedent + " " + before, names)
    return False


def _label_in_clause(frag, row, span, label, names, prior):
    text = frag["context"]
    local = text[row.begin:row.end]
    a = max(span.start-row.begin, 0)
    b = min(span.end-row.begin, len(local))
    same_sentence = prior is not None and prior.sentence == row.sentence
    antecedent = text[prior.sentence:prior.end] if prior else ""
    inherited = same_sentence and _unique_antecedent(antecedent, names)
    selected = local[a:b]
    base = BASELINE.search(local)
    if base and names.search(local) and (BASELINE.search(selected) or ACTION.search(selected)):
        return "baseline_comparison", DESCRIPTIONS["baseline_comparison"]
    if label == "baseline_comparison":
        return None
    if label == "background_mention" and MENTION.search(selected) and names.search(local):
        return label, DESCRIPTIONS[label]
    if label in {"explicit_praise", "criticism"}:
        cue_pattern = POSITIVE if label == "explicit_praise" else NEGATIVE
        for cue in cue_pattern.finditer(local):
            if not a <= cue.start() < cue.end() <= b:
                continue
            governing = text[row.sentence:row.begin+cue.start()]
            if (REPORTED.search(governing)
                    or any(m["subject"].lower() not in {"we", "i"} for m in THIRD_PARTY_REPORT.finditer(governing))
                    or re.search(r"\baccording to\b", text[row.sentence:row.sentence_end], re.I)):
                continue
            if _evaluation_at(label, local, cue, names, antecedent, inherited):
                return label, DESCRIPTIONS[label]
        return None
    for cue in ACTION.finditer(local):
        if not a <= cue.start() < cue.end() <= b:
            continue
        prefix = local[:cue.start()]
        # Non-completion is determined on the governing predicate, including
        # modals/refusals even when the proposal's quote omits its auxiliaries.
        refusal = NEGATE.search(prefix)
        prospective = FUTURE.search(local) if FUTURE.search(prefix) or re.search(r"\bnext year\b", local, re.I) else None
        if refusal or prospective:
            implied_object = re.match(r"\s+(?:it\b|its\b|(?:the|this) (?:benchmark|dataset|model|method)\b)",
                                      local[cue.end():], re.I)
            if names.search(local) or (implied_object and _unique_antecedent(antecedent, names)):
                return ("background_mention", "明确表示未采用目标工作" if refusal else "提出未来使用或扩展的设想")
            continue
        if (label == "resource_reuse" and not REUSE.fullmatch(cue[0])
                or label == "extension" and not EXTEND.fullmatch(cue[0])
                or label == "method_adoption" and EXTEND.fullmatch(cue[0])):
            continue
        if label in SUPPORT and _action_object(local, cue, names, antecedent):
            return label, DESCRIPTIONS[label]
    return None


def classify(frag, span, label, aliases=()):
    """Resolve only predicates covered by the verified source offsets."""
    if label not in DESCRIPTIONS:
        raise ValueError(f"Unknown citation label: {label}")
    text = frag["context"]
    if not (0 <= span.start < span.end <= len(text) and text[span.start:span.end] == span.exact_text):
        raise ValueError("Invalid claim offsets")
    names = names_for(frag, aliases)
    found = set()
    rows = _clauses(text)
    hit_sentences = set()
    for i, row in enumerate(rows):
        if span.start >= row.end or span.end <= row.begin:
            continue
        hit_sentences.add(row.sentence)
        value = _label_in_clause(frag, row, span, label, names, rows[i-1] if i else None)
        if value is not None:
            found.add(value)
    if len(found) != 1 or len(hit_sentences) != 1:
        raise ValueError("Quoted predicate cannot be uniquely attributed to the target")
    return found.pop()


def candidate_claims(frag, aliases=()):
    """Suggest exact spans using the same clause and predicate analysis as the verifier."""
    text = frag["context"]
    result = []
    seen = set()
    for row in _clauses(text):
        raw = text[row.begin:row.end]
        start = row.begin + len(raw) - len(raw.lstrip())
        end = row.begin + len(raw.rstrip(" ,.;:"))
        if end <= start:
            continue
        local = text[start:end]
        for pattern, label in ((BASELINE, "baseline_comparison"), (NEGATIVE, "criticism"),
                               (POSITIVE, "explicit_praise"), (ACTION, "method_adoption"),
                               (MENTION, "background_mention")):
            cue = pattern.search(local)
            if not cue:
                continue
            if pattern == ACTION:
                if EXTEND.fullmatch(cue[0]):
                    label = "extension"
                elif REUSE.fullmatch(cue[0]) and re.search(r"\b(?:benchmark|dataset|data|resource|evaluation|reused?)\b", local, re.I):
                    label = "resource_reuse"
            clip = start
            # Quote the predicate phrase when the full subject/auxiliary is
            # available in context. This keeps long method names out of short quotes.
            if label in {"explicit_praise", "criticism"}:
                copula = re.search(r"\b(?:is|are|was|were|remains?)\s+$", local[:cue.start()], re.I)
                if not copula:
                    copula = re.search(r"\b(?:is|are|was|were)\s+(?=even\s+$)", local[:cue.start()], re.I)
                if copula:
                    clip += copula.end()
            span = QuoteSpan(clip, end, text[clip:end])
            try:
                actual = classify(frag, span, label, aliases)[0]
            except ValueError:
                continue
            key = (actual, span.start, span.end)
            if key not in seen:
                result.append((span, actual))
                seen.add(key)
    return result


def condition_applies(condition_frag, condition_span, target_frag, claim_span, visible):
    """Connect scope by local target, common experiment or an adjacent setup."""
    if condition_frag["version_id"] != target_frag["version_id"]:
        return False
    if condition_frag["locator"]["section"] != target_frag["locator"]["section"]:
        return False
    local, result = condition_frag["context"], target_frag["context"]
    cp, tp = condition_span.start, claim_span.start
    if local[cp:condition_span.end] != condition_span.exact_text or result[tp:claim_span.end] != claim_span.exact_text:
        return False
    row = next((r for r in _clauses(local) if r.begin <= cp < r.end), None)
    target_row = next((r for r in _clauses(result) if r.begin <= tp < r.end), None)
    if row is None or target_row is None or condition_span.end > row.end + 1:
        return False
    setup = local[row.sentence:row.sentence_end]
    condition_clause = local[row.begin:row.end]
    names = names_for(target_frag, ())
    same = condition_frag["fragment_id"] == target_frag["fragment_id"]
    if same:
        if row.sentence == target_row.sentence:
            return row.begin == target_row.begin
        lo, hi = sorted((cp, tp))
        between = result[lo:hi]
    else:
        order = {f["fragment_id"]: n for n, f in enumerate(visible)}
        distance = order[condition_frag["fragment_id"]] - order[target_frag["fragment_id"]]
        if abs(distance) != 1:
            return False
        between = local[cp:] + result[:tp] if distance < 0 else result[tp:] + local[:cp]
    # Outside its own clause, a modifier of another observed outcome cannot
    # become a setup statement simply because both outcomes name the same model.
    if POSITIVE.search(condition_clause) or NEGATIVE.search(condition_clause):
        return False
    if re.search(r"\b(?:when|whenever|while|during|provided that|only if)\b",
                 local[row.begin:condition_span.end], re.I):
        return False
    trial_ids = {m[0].lower() for m in TRIAL_ID.finditer(setup)}
    if trial_ids:
        result_sentence = result[target_row.sentence:target_row.sentence_end]
        return len(trial_ids) == 1 and trial_ids == {m[0].lower() for m in TRIAL_ID.finditer(result_sentence)}
    if EXPERIMENT.search(between) or EXPERIMENT.search(setup):
        return False
    if names.search(condition_clause):
        return True
    if same and cp > tp:
        # A following unlabelled measurement can qualify a result only if it
        # refers back to this trial and is immediately adjacent to that result.
        return bool(words(r"this (?:trial|experiment|study)|these measurements").search(setup) and
                    len(list(_ranges(between, 0, len(between), SENTENCES))) <= 2)
    # A setup introducing the compared population governs subsequent observations
    # until an experiment switches. Generic study descriptions may precede the
    # explicit scope in an adjacent sentence.
    if COLLECTIVE.search(setup):
        return True
    next_sentence = next((r for r in _clauses(local) if r.sentence > row.sentence), None)
    if next_sentence and not EXPERIMENT.search(local[row.sentence:next_sentence.sentence_end]):
        return bool(COLLECTIVE.search(local[next_sentence.sentence:next_sentence.sentence_end]))
    return False
