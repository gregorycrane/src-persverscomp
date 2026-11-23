#!/usr/bin/env python3
"""Realign Węclewski cards by dramatic correspondence, never verse numbers.

The older translations and Węclewski do not share lineation.  Card openings
are therefore transferred through a monotonic alignment of dramatic turns.
Within a matched turn, the boundary is placed at the same relative textual
position.  This preserves scene and speaker correspondence while treating
printed verse numbers as edition-local data only.
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

from lxml import etree
from unidecode import unidecode


TEI = "http://www.tei-c.org/ns/1.0"
NS = {"t": TEI}

ROLE_ALIASES = {
    "chor": "chorus",
    "chorus": "chorus",
    "der chor": "chorus",
    "caly chor": "chorus",
    "spiew choru": "chorus",
    "przodownik choru": "chorus",
    "przodownica choru": "chorus",
    "der chorfuhrer": "chorus-leader",
    "chorfuhrer": "chorus-leader",
    "chorfuhrer des": "chorus-leader",
    "erster halbchor": "chorus-1",
    "erster halbchorfuhrer": "chorus-1",
    "i pol choru": "chorus-1",
    "i polchoru": "chorus-1",
    "i polcho r": "chorus-1",
    "pierwszy polchor": "chorus-1",
    "zweiter halbchor": "chorus-2",
    "zweiter halbchorfuhrer": "chorus-2",
    "ii pol choru": "chorus-2",
    "ii polchoru": "chorus-2",
    "ii polcho r": "chorus-2",
    "drugi polchor": "chorus-2",
    "bote": "messenger",
    "der bote": "messenger",
    "herold": "messenger",
    "der herold": "messenger",
    "messenger": "messenger",
    "goniec": "messenger",
    "posel": "messenger",
    "diener": "servant",
    "der diener": "servant",
    "slave": "servant",
    "servant": "servant",
    "sluga": "servant",
    "sluzebnica": "servant",
    "wachter": "guard",
    "der wachter": "guard",
    "stroz": "guard",
    "pelasgos": "king",
    "kaplan": "priest",
    "pan okretu": "merchant",
    "kolonejczyk": "stranger",
    "poslaniec": "messenger",
    "wieszczka pytyjska": "pythia",
    "kilisa": "nurse",
    "darej os": "darius",
    "darejos": "darius",
    "kaplanki": "chorus",
    "chor sluzebnic": "chorus",
    "amme": "nurse",
    "die amme": "nurse",
    "mamka": "nurse",
    "greis": "old-man",
    "der greis": "old-man",
    "starzec": "old-man",
    "inny": "chorus",
    "choru dzial iv": "chorus",
    "erster greis des chores": "chorus",
    "erster greis": "chorus",
    "zweiter": "chorus",
    "dritter": "chorus",
    "vierter": "chorus",
    "funfter": "chorus",
    "sechster": "chorus",
    "siebenter": "chorus",
    "achter": "chorus",
    "neunter": "chorus",
    "zehnter": "chorus",
    "elfter": "chorus",
    "zwolfter": "chorus",
    "erste jungfrau des chores": "maiden-1",
    "erste jungfrau": "maiden-1",
    "zweite": "maiden-2",
    "dritte": "maiden-3",
    "vierte": "maiden-4",
    "funfte": "maiden-5",
    "sechste": "maiden-6",
    "siebente": "maiden-7",
    "achte": "maiden-8",
    "neunte": "maiden-9",
    "zehnte": "maiden-10",
    "eilfte": "maiden-11",
    "zwolfte": "maiden-12",
    "padagog": "tutor",
    "paedagog": "tutor",
    "pedagog": "tutor",
    "kopreus": "herald",
    "wozny": "messenger",
    "pasterz": "herdsman",
    "wiesniak": "farmer",
    "staruszka": "old-woman",
    "przodownik i polchoru": "chorus",
    "przodownik ii polchoru": "chorus",
    "i polchoru": "chorus",
    "ii polchoru": "chorus",
    "polchoru i": "chorus",
    "polchoru ii": "chorus",
    "polchor i": "chorus",
    "polchor ii": "chorus",
    # Bacchae: canonical Greek and Węclewski's Polish spellings.
    "dionusos": "dionysus",
    "dionizos": "dionysus",
    "dyonizos": "dionysus",
    "teiresias": "tiresias",
    "tejrezyasz": "tiresias",
    "kadmos": "cadmus",
    "penteus": "pentheus",
    "pentej": "pentheus",
    "agaue": "agave",
    "agaui": "agave",
    "agawe": "agave",
}

GREEK_ROLE_ALIASES = {
    "Διόνυσος": "dionysus",
    "Χορός": "chorus",
    "Τειρεσίας": "tiresias",
    "Κάδμος": "cadmus",
    "Πενθεύς": "pentheus",
    "Θεράπων": "servant",
    "Ἄγγελος": "messenger",
    "Ἄγγελος Β": "messenger",
    "Ἀγαύη": "agave",
    "Φύλαξ": "guard",
    "Βασιλεύς": "king",
    "Πελασγός": "king",
    "Ἱερεύς": "priest",
    "Ἔμπορος": "merchant",
    "Ξένος": "stranger",
    "Κῆρυξ": "messenger",
    "Τροφός": "nurse",
    "Πρέσβυς": "old-man",
    "Πυθιάς": "pythia",
    "Ἐξάγγελος": "servant",
    "Θεράπαινα": "chorus",
    "Δαναΐς": "chorus",
    "Χορὸς Θεραπαινῶν": "chorus",
    "Προπομποί": "chorus",
}


def q(name: str) -> str:
    return f"{{{TEI}}}{name}"


def normalize_speaker(value: str) -> str:
    value = re.sub(r"\([^)]*\)", " ", value).strip()
    if value in GREEK_ROLE_ALIASES:
        return GREEK_ROLE_ALIASES[value]
    value = unidecode(value).lower().replace("ſ", "s").replace("ß", "ss")
    value = "".join(c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c))
    value = re.sub(r"[^a-z0-9]+", " ", value).strip()
    value = re.sub(r"^(?:der|die|das)\s+", "", value)
    maiden = re.fullmatch(r"dziewica\s+([0-9 ]+)", value)
    if maiden:
        return "chorus"
    if value.startswith("choru dzial"):
        return "chorus"
    if value in ROLE_ALIASES:
        return ROLE_ALIASES[value]
    if value.startswith(("khoros", "khoros ", "emikhor", "hemikhor")):
        return "chorus"
    if value.startswith("aggelos") or value.startswith("angelos"):
        return "messenger"
    if value in {"therapon", "therapaina"}:
        return "servant"
    if value == "trophos":
        return "nurse"
    if value.startswith("paidagogos"):
        return "tutor"
    if value == "kerux":
        return "herald"
    if value == "presbutes":
        return "old-man"
    if value == "boukolos":
        return "herdsman"
    if value == "autourgos":
        return "farmer"
    if value == "graus":
        return "old-woman"
    # Normalize common transliteration differences without conflating roles.
    return value.replace("ph", "f").replace("th", "t").replace("y", "i")


def _passage(lines: list[etree._Element]) -> str | None:
    numbers = [line.get("n") for line in lines if line.get("n")]
    if not numbers:
        return None
    return numbers[0] if len(numbers) == 1 else f"{numbers[0]}-{numbers[-1]}"


def align_corresp_to_greek(
    doc: etree._ElementTree,
    greek_path: Path,
    overrides: dict[int, str] | None = None,
) -> dict:
    """Align dramatic turns to canonical Greek and write precise ``@corresp``.

    Card milestones describe viewer windows; they do not describe the scope of
    a speech.  A speech correspondence therefore comes only from its matched
    Greek dramatic turn.  Individual Polish lines receive a correspondence
    only where the two editions have the same number of lines, avoiding false
    precision when their lineation differs.
    """
    greek = etree.parse(str(greek_path))
    reference = greek.xpath("//t:body//t:sp", namespaces=NS)
    target = doc.xpath("//t:body//t:sp", namespaces=NS)
    mapping = align_speeches(reference, target, min_similarity=-2.0)
    inverse = {target_index: ref_index for ref_index, target_index in mapping.items()}
    urn = greek.xpath("string(//t:body//t:div[@type='edition'][1]/@n)", namespaces=NS)
    if not urn:
        urn = f"urn:cts:greekLit:{greek_path.name.split('.perseus-', 1)[0]}.perseus-grc2"

    for sp in target:
        sp.attrib.pop("corresp", None)
        for child in sp.xpath(".//t:lg | .//t:l", namespaces=NS):
            child.attrib.pop("corresp", None)

    # A one-to-one sequence alignment supplies reliable anchors, but dramatic
    # editions frequently combine several chorus turns or divide one lyric
    # turn among half-choruses.  Expand the anchors into contiguous reference
    # spans before writing @corresp.  This is the essential distinction from
    # treating either edition's printed verse numbers as shared lineation.
    assigned: dict[int, set[int]] = {
        target_index: {ref_index} for target_index, ref_index in inverse.items()
    }
    for target_index, sp in enumerate(target):
        if target_index in assigned:
            continue
        previous = next(
            (inverse[i] for i in range(target_index - 1, -1, -1) if i in inverse),
            0,
        )
        following = next(
            (inverse[i] for i in range(target_index + 1, len(target)) if i in inverse),
            len(reference) - 1,
        )
        candidates = range(min(previous, following), max(previous, following) + 1)
        midpoint = (previous + following) / 2
        best = max(
            candidates,
            key=lambda i: (
                similarity(speaker_text(reference[i]), speaker_text(sp)),
                -abs(i - midpoint),
            ),
        )
        assigned[target_index] = {best}

    # Attribute skipped Greek turns to the adjacent translated turn whose
    # dramatic role matches.  Long same-speaker odes thereby receive their
    # complete canonical span instead of only one arbitrary constituent turn.
    for target_index in range(len(target) - 1):
        left = max(assigned[target_index])
        right = min(assigned[target_index + 1])
        for ref_index in range(left + 1, right):
            left_score = similarity(
                speaker_text(reference[ref_index]), speaker_text(target[target_index])
            )
            right_score = similarity(
                speaker_text(reference[ref_index]), speaker_text(target[target_index + 1])
            )
            assigned[target_index if left_score >= right_score else target_index + 1].add(ref_index)
    for ref_index in range(0, min(assigned[0])):
        assigned[0].add(ref_index)
    for ref_index in range(max(assigned[len(target) - 1]) + 1, len(reference)):
        assigned[len(target) - 1].add(ref_index)

    rows = []
    for target_index, sp in enumerate(target):
        ref_indices = sorted(assigned[target_index])
        greek_lines = [
            line for ref_index in ref_indices for line in _descendant_lines(reference[ref_index])
        ]
        passage = _passage(greek_lines)
        if passage is None:
            continue
        corresp = f"{urn}:{passage}"
        sp.set("corresp", corresp)
        polish_lines = _descendant_lines(sp)
        if len(ref_indices) == 1 and len(polish_lines) == len(greek_lines):
            for polish_line, greek_line in zip(polish_lines, greek_lines):
                polish_line.set("corresp", f"{urn}:{greek_line.get('n')}")
        rows.append({
            "target_speech": target_index,
            "reference_speech": ref_indices[0],
            "reference_speeches": ref_indices,
            "target_speaker": speaker_text(sp),
            "reference_speaker": speaker_text(reference[ref_indices[0]]),
            "passage": passage,
        })

    for target_index, passage in (overrides or {}).items():
        sp = target[target_index]
        corresp = f"{urn}:{passage}"
        sp.set("corresp", corresp)
        lines = _descendant_lines(sp)
        for line in lines:
            line.attrib.pop("corresp", None)
        if len(lines) == 1 and "-" not in passage:
            lines[0].set("corresp", corresp)

    unresolved = [
        {"target_speech": i, "speaker": speaker_text(sp), "text": " ".join(sp.itertext()).strip()[:120]}
        for i, sp in enumerate(target) if not sp.get("corresp")
    ]
    return {
        "reference_speeches": len(reference),
        "target_speeches": len(target),
        "mapped_speeches": len(rows),
        "unresolved": unresolved,
        "alignments": rows,
    }


def _passage_bounds(corresp: str, line_order: dict[str, int]) -> tuple[int, int]:
    passage = corresp.rsplit(":", 1)[-1]
    if "-" in passage:
        start, end = passage.split("-", 1)
    else:
        start = end = passage
    return line_order[start], line_order[end]


def _line_position(label: str, line_order: dict[str, int]) -> int:
    """Locate a canonical label, including a numbered lacuna boundary."""
    if label in line_order:
        return line_order[label]
    match = re.match(r"\d+", label or "")
    if not match:
        raise ValueError(f"Unknown canonical line label: {label}")
    wanted = int(match.group())
    numbered = []
    for candidate, position in line_order.items():
        candidate_match = re.match(r"\d+", candidate)
        if candidate_match:
            numbered.append((int(candidate_match.group()), position))
    later = [row for row in numbered if row[0] > wanted]
    if later:
        return min(later, key=lambda row: (row[0], row[1]))[1]
    earlier = [row for row in numbered if row[0] < wanted]
    if earlier:
        return max(earlier, key=lambda row: (row[0], row[1]))[1]
    raise ValueError(f"Cannot locate canonical line label: {label}")


def relocate_cards_from_corresp(
    doc: etree._ElementTree,
    greek_path: Path,
    line_overrides: dict[str, int] | None = None,
) -> dict:
    """Place every viewer card from exact canonical speech correspondences."""
    greek = etree.parse(str(greek_path))
    greek_lines = greek.xpath("//t:body//t:l[@n]", namespaces=NS)
    line_order = {line.get("n"): i for i, line in enumerate(greek_lines)}
    speeches = doc.xpath("//t:body//t:sp", namespaces=NS)
    spans = []
    for index, sp in enumerate(speeches):
        corresp = sp.get("corresp")
        if not corresp:
            raise ValueError(f"Speech {index} has no canonical correspondence")
        # OCR can preserve an empty dramatic label.  It may retain its reviewed
        # @corresp, but it cannot host a viewer boundary.
        if not _descendant_lines(sp):
            continue
        start, end = _passage_bounds(corresp, line_order)
        spans.append((start, end, index, sp))

    cards = doc.xpath("//t:body//t:milestone[@unit='card']", namespaces=NS)
    for card in cards:
        _detach_preserving_tail(card)

    placements = []
    grouped: dict[tuple[int, int], list[etree._Element]] = {}
    canonical_labels = [
        card.get("n")
        for card in greek.xpath("//t:body//t:milestone[@unit='card']", namespaces=NS)
    ]
    canonical_order = {label: index for index, label in enumerate(canonical_labels)}
    card_order = {
        id(card): canonical_order.get(card.get("n"), len(canonical_order) + index)
        for index, card in enumerate(cards)
    }
    for card in cards:
        card_ref = card.get("corresp") or ""
        start_label = card_ref.rsplit(":", 1)[-1].split("-", 1)[0]
        start_pos = _line_position(start_label, line_order)
        containing = [row for row in spans if row[0] <= start_pos <= row[1]]
        if containing:
            # Several translated half-chorus turns may share one canonical
            # Greek speech span.  A card opening at that span belongs before
            # the first translated division, not the last one.
            span_start, span_end, speech_index, sp = containing[0]
        else:
            later = [row for row in spans if row[0] >= start_pos]
            if not later:
                span_start, span_end, speech_index, sp = spans[-1]
            else:
                span_start, span_end, speech_index, sp = later[0]
        lines = _descendant_lines(sp)
        if not lines:
            raise ValueError(f"Speech {speech_index} has no lines for card {card.get('n')}")
        if card.get("n") in (line_overrides or {}):
            line_index = line_overrides[card.get("n")]
            if not 0 <= line_index < len(lines):
                raise ValueError(f"Invalid line override for card {card.get('n')}: {line_index}")
        elif start_pos <= span_start:
            line_index = 0
        else:
            fraction = (start_pos - span_start) / max(1, span_end - span_start + 1)
            line_index = min(len(lines) - 1, int(fraction * len(lines)))
        line = lines[line_index]
        grouped.setdefault((speech_index, line_index), []).append(card)
        placements.append({
            "card": card.get("n"),
            "start": start_label,
            "target_speech": speech_index,
            "target_speaker": speaker_text(sp),
            "target_line": line_index,
            "target_text": " ".join(line.itertext()).strip(),
        })

    # Multiple canonical cards can open at the same translated line (most
    # often where the older edition omits an interpolated passage).  Insert
    # ties as one ordered group so repeated insertion cannot reverse them.
    for (speech_index, line_index), same_place in sorted(grouped.items(), reverse=True):
        sp = speeches[speech_index]
        lines = _descendant_lines(sp)
        same_place.sort(key=lambda card: card_order[id(card)])
        if line_index == 0:
            # Put an opening boundary directly after <speaker>.  The poetry
            # parser can then route the heading and the speech together.
            speaker = sp.find(q("speaker"))
            offset = sp.index(speaker) + 1 if speaker is not None else 0
            for card in same_place:
                sp.insert(offset, card)
                offset += 1
        else:
            line = lines[line_index]
            parent = line.getparent()
            offset = parent.index(line)
            for card in same_place:
                parent.insert(offset, card)
                offset += 1
    _ensure_nonempty_cards(doc)
    return {"cards": len(cards), "placements": placements}


def _ensure_nonempty_cards(doc: etree._ElementTree) -> None:
    """Represent a canonically present but untranslated card explicitly."""
    cards = doc.xpath("//t:body//t:milestone[@unit='card']", namespaces=NS)
    for index, card in enumerate(cards):
        following_card = cards[index + 1] if index + 1 < len(cards) else None
        following_lines = card.xpath("following::t:l[1]", namespaces=NS)
        if following_lines:
            active = following_lines[0].xpath(
                "preceding::t:milestone[@unit='card'][1]", namespaces=NS
            )
            if active and active[0] is card:
                continue
        parent = card.getparent()
        if parent.tag == q("lg"):
            line = etree.Element(q("l"), type="editorial-gap")
            etree.SubElement(line, q("gap"), reason="omitted")
            parent.insert(parent.index(card) + 1, line)
        else:
            lg = etree.Element(q("lg"))
            line = etree.SubElement(lg, q("l"), type="editorial-gap")
            etree.SubElement(line, q("gap"), reason="omitted")
            parent.insert(parent.index(card) + 1, lg)


def set_corresp_sequence(
    doc: etree._ElementTree,
    greek_urn: str,
    start_text: str,
    passages: list[str],
) -> None:
    """Apply a manually reviewed consecutive speech alignment.

    ``start_text`` identifies the first translated turn, making the review
    stable even if preceding OCR cleanup changes speech indices.
    """
    speeches = doc.xpath("//t:body//t:sp", namespaces=NS)
    starts = [
        i for i, sp in enumerate(speeches)
        if " ".join(sp.xpath(".//t:l//text()", namespaces=NS)).strip().startswith(start_text)
    ]
    if len(starts) != 1:
        raise ValueError(f"Expected one speech beginning {start_text!r}; found {len(starts)}")
    selected = speeches[starts[0]:starts[0] + len(passages)]
    if len(selected) != len(passages):
        raise ValueError("Reviewed correspondence sequence extends beyond the document")
    for sp, passage in zip(selected, passages):
        corresp = f"{greek_urn}:{passage}"
        sp.set("corresp", corresp)
        lines = _descendant_lines(sp)
        if len(lines) == 1 and "-" not in passage:
            lines[0].set("corresp", corresp)


def speaker_text(sp: etree._Element) -> str:
    return " ".join(sp.xpath("./t:speaker//text()", namespaces=NS)).strip()


def similarity(left: str, right: str) -> float:
    a, b = normalize_speaker(left), normalize_speaker(right)
    if not a or not b:
        return -2.0
    if a == b:
        return 4.0
    if a in b or b in a:
        return 3.0
    ratio = max(
        SequenceMatcher(None, a, b).ratio(),
        SequenceMatcher(None, a.replace(" ", ""), b.replace(" ", "")).ratio(),
    )
    return 3.0 * ratio - 1.4 if ratio >= 0.48 else -2.0


def align_speeches(
    reference: list[etree._Element],
    target: list[etree._Element],
    min_similarity: float = 0.0,
) -> dict[int, int]:
    """Needleman-Wunsch alignment of dramatic turns by speaker and order."""
    n, m, gap = len(reference), len(target), -1.25
    scores = [[0.0] * (m + 1) for _ in range(n + 1)]
    back = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        scores[i][0], back[i][0] = i * gap, 0
    for j in range(1, m + 1):
        scores[0][j], back[0][j] = j * gap, 1
    left = [speaker_text(sp) for sp in reference]
    right = [speaker_text(sp) for sp in target]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            options = (
                scores[i - 1][j] + gap,
                scores[i][j - 1] + gap,
                scores[i - 1][j - 1] + similarity(left[i - 1], right[j - 1]),
            )
            choice = max(range(3), key=options.__getitem__)
            scores[i][j], back[i][j] = options[choice], choice
    mapping: dict[int, int] = {}
    i, j = n, m
    while i or j:
        choice = back[i][j]
        if choice == 2:
            if similarity(left[i - 1], right[j - 1]) >= min_similarity:
                mapping[i - 1] = j - 1
            i, j = i - 1, j - 1
        elif choice == 0:
            i -= 1
        else:
            j -= 1
    return mapping


def _descendant_lines(node: etree._Element) -> list[etree._Element]:
    return node.xpath(".//t:l", namespaces=NS)


def _detach_preserving_tail(node: etree._Element) -> None:
    """Detach an inline milestone without moving the text in its tail."""
    parent = node.getparent()
    index = parent.index(node)
    if node.tail:
        if index:
            previous = parent[index - 1]
            previous.tail = (previous.tail or "") + node.tail
        else:
            parent.text = (parent.text or "") + node.tail
        node.tail = None
    parent.remove(node)


def _card_position(card: etree._Element, sp: etree._Element) -> float:
    lines = _descendant_lines(sp)
    if not lines:
        return 0.0
    preceding = set(card.xpath("preceding::t:l", namespaces=NS))
    count = sum(line in preceding for line in lines)
    return min(1.0, count / len(lines))


def _line_count(sp: etree._Element) -> int:
    return max(1, len(_descendant_lines(sp)))


def _cumulative_starts(speeches: list[etree._Element]) -> list[int]:
    starts, total = [], 0
    for sp in speeches:
        starts.append(total)
        total += _line_count(sp)
    return starts


def _locate_line(speeches: list[etree._Element], starts: list[int], position: float) -> tuple[int, float]:
    position = max(0.0, min(position, starts[-1] + _line_count(speeches[-1]) - 1))
    index = 0
    for i, start in enumerate(starts):
        if start <= position:
            index = i
        else:
            break
    ratio = (position - starts[index]) / _line_count(speeches[index])
    return index, max(0.0, min(1.0, ratio))


def _fallback_target(
    ref_index: int,
    ratio: float,
    mapping: dict[int, int],
    reference: list[etree._Element],
    target: list[etree._Element],
) -> tuple[int, float, int]:
    """Interpolate through aligned turns using textual progress, not numbers."""
    before = [(i, j) for i, j in mapping.items() if i < ref_index]
    after = [(i, j) for i, j in mapping.items() if i > ref_index]
    ref_starts = _cumulative_starts(reference)
    target_starts = _cumulative_starts(target)
    ref_pos = ref_starts[ref_index] + ratio * _line_count(reference[ref_index])
    if before and after:
        li, lj = max(before)
        ri, rj = min(after)
        ref_left, ref_right = ref_starts[li], ref_starts[ri]
        fraction = (ref_pos - ref_left) / max(1, ref_right - ref_left)
        target_pos = target_starts[lj] + fraction * (target_starts[rj] - target_starts[lj])
        ti, tr = _locate_line(target, target_starts, target_pos)
        return ti, tr, ri - li
    if before:
        li, lj = max(before)
        delta = ref_pos - ref_starts[li]
        ti, tr = _locate_line(target, target_starts, target_starts[lj] + delta)
        return ti, tr, ref_index - li
    if after:
        ri, rj = min(after)
        delta = ref_starts[ri] - ref_pos
        ti, tr = _locate_line(target, target_starts, target_starts[rj] - delta)
        return ti, tr, ri - ref_index
    fraction = ref_pos / max(1, ref_starts[-1] + _line_count(reference[-1]))
    total = target_starts[-1] + _line_count(target[-1])
    ti, tr = _locate_line(target, target_starts, fraction * total)
    return ti, tr, len(reference)


def _reference_speech(card: etree._Element, speeches: list[etree._Element]) -> tuple[int, float]:
    ancestors = card.xpath("ancestor::t:sp[1]", namespaces=NS)
    if ancestors:
        sp = ancestors[0]
        return speeches.index(sp), _card_position(card, sp)
    following = card.xpath("following::t:sp[1]", namespaces=NS)
    if following:
        return speeches.index(following[0]), 0.0
    return len(speeches) - 1, 1.0


def realign_document(doc: etree._ElementTree, reference_path: Path) -> dict:
    """Relocate existing cards in *doc* through a reviewed translation."""
    reference = etree.parse(str(reference_path))
    target_speeches = doc.xpath("//t:body//t:sp", namespaces=NS)
    ref_speeches = reference.xpath("//t:body//t:sp", namespaces=NS)
    mapping = align_speeches(ref_speeches, target_speeches)
    target_cards = doc.xpath("//t:body//t:milestone[@unit='card']", namespaces=NS)
    target_by_label = {card.get("n"): card for card in target_cards}
    ref_cards = reference.xpath("//t:body//t:milestone[@unit='card']", namespaces=NS)
    placements: dict[tuple[int, int], list[etree._Element]] = {}
    confidence = []

    for card in target_cards:
        _detach_preserving_tail(card)

    ref_by_label = {card.get("n"): card for card in ref_cards}
    for label, card in target_by_label.items():
        ref_card = ref_by_label.get(label)
        if ref_card is None:
            base = re.match(r"\d+", label or "")
            ref_card = ref_by_label.get(base.group()) if base else None
        if ref_card is None:
            raise ValueError(f"No dramatic reference placement for card {label}")
        ref_index, ratio = _reference_speech(ref_card, ref_speeches)
        target_index = mapping.get(ref_index)
        direct = target_index is not None
        anchor_span = 0
        if target_index is None:
            target_index, ratio, anchor_span = _fallback_target(
                ref_index, ratio, mapping, ref_speeches, target_speeches
            )
        target_sp = target_speeches[target_index]
        lines = _descendant_lines(target_sp)
        line_index = min(len(lines) - 1, max(0, round(ratio * len(lines)))) if lines else 0
        placements.setdefault((target_index, line_index), []).append(card)
        confidence.append({
            "card": label,
            "reference_speech": ref_index,
            "target_speech": target_index,
            "reference_speaker": speaker_text(ref_speeches[ref_index]),
            "target_speaker": speaker_text(target_sp),
            "speaker_score": similarity(speaker_text(ref_speeches[ref_index]), speaker_text(target_sp)),
            "direct": direct,
            "anchor_span": anchor_span,
            "relative_position": round(ratio, 4),
        })

    # Insert in canonical label order at each location without reversing ties.
    card_order = {card.get("n"): i for i, card in enumerate(target_cards)}
    for (sp_index, line_index), cards in sorted(placements.items(), reverse=True):
        sp = target_speeches[sp_index]
        lines = _descendant_lines(sp)
        cards.sort(key=lambda card: card_order[card.get("n")])
        if lines:
            target = lines[line_index]
            parent = target.getparent()
            offset = parent.index(target)
            for card in cards:
                parent.insert(offset, card)
                offset += 1
        else:
            speaker = sp.find(q("speaker"))
            offset = sp.index(speaker) + 1 if speaker is not None else 0
            for card in cards:
                sp.insert(offset, card)
                offset += 1

    # Recompute speech ranges from relocated cards and the preceding active card.
    active = None
    for sp in target_speeches:
        cards = sp.xpath(".//t:milestone[@unit='card']", namespaces=NS)
        refs = [card.get("corresp") for card in cards if card.get("corresp")]
        start_ref = active or (refs[0] if refs else None)
        end_ref = refs[-1] if refs else active
        if start_ref and end_ref:
            start = start_ref.rsplit(":", 1)[1].split("-", 1)[0]
            end = end_ref.rsplit(":", 1)[1].split("-", 1)[-1]
            prefix = start_ref.rsplit(":", 1)[0]
            sp.set("corresp", f"{prefix}:{start}-{end}")
        elif "corresp" in sp.attrib:
            del sp.attrib["corresp"]
        if refs:
            active = refs[-1]

    low = [
        row for row in confidence
        if (row["direct"] and row["speaker_score"] < 0.0)
        or (not row["direct"] and row["anchor_span"] > 12)
    ]
    return {
        "reference_speeches": len(ref_speeches),
        "target_speeches": len(target_speeches),
        "mapped_speeches": len(mapping),
        "cards": len(target_cards),
        "low_confidence": low,
        "placements": confidence,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("tei", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("--audit", type=Path)
    args = parser.parse_args()
    doc = etree.parse(str(args.tei))
    audit = realign_document(doc, args.reference)
    doc.write(str(args.tei), encoding="UTF-8", xml_declaration=True, pretty_print=True)
    if args.audit:
        args.audit.parent.mkdir(parents=True, exist_ok=True)
        args.audit.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in audit.items() if k != "placements"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
