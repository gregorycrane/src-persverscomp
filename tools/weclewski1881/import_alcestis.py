#!/usr/bin/env python3
"""Build Węclewski's 1881 Polish Alcestis from the supplied Hathi OCR.

The printed line anchors belong to Węclewski's source.  Murray card openings
are transferred from the reviewed Donner Alcestis, whose native verse sequence
tracks the same play closely.  Between printed five-line anchors, a card is
opened at the nearest following OCR verse line.  This creates a conservative
navigation alignment without pretending that the source line numbers are
Murray line numbers.
"""

from __future__ import annotations

import argparse
import re
import unicodedata
from pathlib import Path

from lxml import etree
from realign_cards import align_corresp_to_greek, realign_document, relocate_cards_from_corresp


TEI = "http://www.tei-c.org/ns/1.0"
CTS = "http://chs.harvard.edu/xmlns/cts"
XML = "http://www.w3.org/XML/1998/namespace"
NS = {"tei": TEI}
URN = "urn:cts:greekLit:tlg0006.tlg002.weclewski1881-pol1"
REF_URN = "urn:cts:greekLit:tlg0006.tlg002.perseus-grc2"

SPEAKERS = {
    "Apolon": "Apolon",
    "A polon": "Apolon",
    "Śmierć": "Śmierć",
    "Śpiew chóru": "Chór",
    "Spiew chóru": "Chór",
    "Chór cały": "Chór",
    "Cały chór": "Chór",
    "Chór": "Chór",
    "Przodownik chóru": "Przodownik chóru",
    "Przodownik chór u": "Przodownik chóru",
    "Służebnica": "Służebnica",
    "Alcestys": "Alcestys",
    "Alcesty s": "Alcestys",
    "Admet": "Admet",
    "Eumelos": "Eumelos",
    "Herakles": "Herakles",
    "Feres": "Feres",
    "Sługa": "Sługa",
    "[Chór]": "Chór",
}

ANCHOR_FIXES = {295: 395, 45: 645, 1990: 1090}


def q(name: str) -> str:
    return f"{{{TEI}}}{name}"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("ocr", type=Path)
    p.add_argument("donner", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--greek", type=Path)
    return p.parse_args()


def card_map(donner: Path) -> list[tuple[int, str, str]]:
    """Return (native opening, card label, reference range)."""
    doc = etree.parse(str(donner))
    result = []
    for milestone in doc.xpath("//tei:milestone[@unit='card']", namespaces=NS):
        following = milestone.xpath("following::tei:l[1]", namespaces=NS)
        if not following:
            continue
        match = re.match(r"\d+", following[0].get("n", ""))
        if not match:
            continue
        result.append(
            (int(match.group()), milestone.get("n"), milestone.get("corresp").rsplit(":", 1)[1])
        )
    return result


def source_slice(raw: str) -> tuple[list[str], list[str]]:
    start = raw.index("## p. 11 (#59)")
    notes = raw.index("UWAGI I OBJAŚNIENIA.", start)
    end = raw.index("II. ANDROMACHE.", notes)
    return raw[start:notes].splitlines(), raw[notes:end].splitlines()


def speaker_line(text: str) -> tuple[str, str | None] | None:
    def key(value: str) -> str:
        value = unicodedata.normalize("NFKD", value)
        return "".join(ch.lower() for ch in value if ch.isalnum() and not unicodedata.combining(ch))

    def same_label(value: str, source: str) -> bool:
        value_key, source_key = key(value), key(source)
        return value_key == source_key or (
            not any(ch.isdigit() for ch in source_key)
            and value_key.replace("1", "l") == source_key
        )

    for source, normalized in SPEAKERS.items():
        if same_label(text.rstrip(".,*"), source):
            return normalized, None
        if "(" in text:
            prefix, stage = text.split("(", 1)
            if same_label(prefix, source) and re.fullmatch(r".*\)[.,]?", stage):
                return normalized, "(" + stage.rstrip(".,")
    return None


def add_text(parent: etree._Element, text: str) -> None:
    line = etree.SubElement(parent, q("l"))
    line.text = text


def build_body(body: etree._Element, lines: list[str], cards: list[tuple[int, str, str]]) -> None:
    translation = etree.SubElement(
        body,
        q("div"),
        type="translation",
        n=URN,
        attrib={f"{{{XML}}}lang": "pol"},
    )
    current_sp = None
    current_lg = None
    stage_buffer: list[str] = []
    in_stage = False
    pending_anchor: int | None = None
    estimated_line = 0
    card_index = 0
    seen_cards: set[str] = set()
    active_ref: str | None = None

    def ensure_speech() -> etree._Element:
        nonlocal current_sp, current_lg
        if current_sp is None:
            current_sp = etree.SubElement(translation, q("sp"))
            etree.SubElement(current_sp, q("speaker")).text = "Chór"
            current_lg = None
        return current_sp

    def flush_stage() -> None:
        nonlocal stage_buffer, in_stage, current_lg
        if not stage_buffer:
            return
        target = current_sp if current_sp is not None else translation
        etree.SubElement(target, q("stage")).text = " ".join(stage_buffer)
        stage_buffer = []
        in_stage = False
        current_lg = None

    def open_cards(position: int) -> None:
        nonlocal card_index, current_lg, active_ref
        if card_index < len(cards) and cards[card_index][0] <= position:
            _, label, ref_range = cards[card_index]
            if label not in seen_cards:
                sp = ensure_speech()
                etree.SubElement(
                    sp,
                    q("milestone"),
                    unit="card",
                    n=label,
                    corresp=f"{REF_URN}:{ref_range}",
                )
                seen_cards.add(label)
                current_lg = None
                active_ref = ref_range
            card_index += 1

    def align_speech(sp: etree._Element) -> None:
        if active_ref is None:
            return
        start, end = active_ref.split("-", 1) if "-" in active_ref else (active_ref, active_ref)
        existing = sp.get("corresp")
        if existing:
            old = existing.rsplit(":", 1)[1]
            old_start = old.split("-", 1)[0]
            sp.set("corresp", f"{REF_URN}:{old_start}-{end}")
        else:
            sp.set("corresp", f"{REF_URN}:{start}-{end}")

    page_re = re.compile(r"^## p\. ([^ ]+) \(#(\d+)\)")
    anchor_re = re.compile(r"^(\d{1,4})\.\s*(.*)$")
    for raw_line in lines:
        text = raw_line.strip()
        page = page_re.match(text)
        if page:
            flush_stage()
            target = current_lg if current_lg is not None else (current_sp if current_sp is not None else translation)
            etree.SubElement(
                target,
                q("pb"),
                n=page.group(1),
                facs=f"https://hdl.handle.net/2027/hvd.hn4yfm?urlappend=%3Bseq={page.group(2)}",
            )
            continue
        if not text or re.fullmatch(r"\d+", text):
            continue
        speaker = speaker_line(text)
        if speaker:
            flush_stage()
            current_sp = etree.SubElement(translation, q("sp"))
            etree.SubElement(current_sp, q("speaker")).text = speaker[0]
            if speaker[1]:
                etree.SubElement(current_sp, q("stage")).text = speaker[1]
            current_lg = None
            continue
        if re.match(r"^(?:Strofa|Antistrofa|Epodos|System)\b", text):
            text = "(" + text if not text.startswith("(") else text
            if not text.endswith(")"):
                text += ")"
        if text.startswith("(") and ")" in text:
            close = text.index(")")
            target = current_sp if current_sp is not None else translation
            etree.SubElement(target, q("stage")).text = text[: close + 1]
            current_lg = None
            text = text[close + 1 :].lstrip(" .,;:*-—")
            if not text:
                continue
        if re.match(r"^[({](?:Wstęp|Prolog|Parodos|Epejsodion|Stasimon|Exodos|Kommos)\b", text, re.I):
            flush_stage()
            target = current_sp if current_sp is not None else translation
            etree.SubElement(target, q("stage")).text = text
            current_lg = None
            continue
        if text.startswith("(") or in_stage:
            stage_buffer.append(text)
            in_stage = not bool(re.search(r"\)[.,;:]?$", text))
            if not in_stage:
                flush_stage()
            continue
        if text.startswith("[Chór.]"):
            flush_stage()
            current_sp = etree.SubElement(translation, q("sp"))
            etree.SubElement(current_sp, q("speaker")).text = "Chór"
            current_lg = None
            open_cards(1130)
            continue
        if text in {"[Różne postacie na się bóstwo wkłada;"}:
            text = text.lstrip("[")
        if text.endswith("]"):
            text = text[:-1]
        anchor = anchor_re.match(text)
        if anchor:
            number = int(anchor.group(1))
            corrected = ANCHOR_FIXES.get(number)
            if corrected is not None and (number > 1500 or number < estimated_line - 100):
                number = corrected
            pending_anchor = number
            text = anchor.group(2)
            if not text:
                continue
        if pending_anchor is not None:
            estimated_line = pending_anchor
            pending_anchor = None
        else:
            estimated_line += 1
        open_cards(estimated_line)
        sp = ensure_speech()
        align_speech(sp)
        if current_lg is None or current_lg.getparent() is not sp:
            current_lg = etree.SubElement(sp, q("lg"))
        add_text(current_lg, text)

    flush_stage()
    while card_index < len(cards):
        _, label, ref_range = cards[card_index]
        if label not in seen_cards:
            sp = ensure_speech()
            etree.SubElement(sp, q("milestone"), unit="card", n=label, corresp=f"{REF_URN}:{ref_range}")
        card_index += 1

    # Page-break OCR occasionally repeats a bare speaker heading.  It carries
    # no text or stage direction and should not become an empty dramatic turn.
    for sp in list(translation.findall(q("sp"))):
        if len(sp) == 1 and sp.find(q("speaker")) is not None:
            translation.remove(sp)

def build_notes(back: etree._Element, lines: list[str]) -> None:
    div = etree.SubElement(back, q("div"), type="notes")
    etree.SubElement(div, q("head")).text = "Uwagi i objaśnienia"
    current = None
    page_re = re.compile(r"^## p\. ([^ ]+) \(#(\d+)\)")
    for raw in lines:
        text = raw.strip()
        page = page_re.match(text)
        if page:
            etree.SubElement(
                div,
                q("pb"),
                n=page.group(1),
                facs=f"https://hdl.handle.net/2027/hvd.hn4yfm?urlappend=%3Bseq={page.group(2)}",
            )
            continue
        if not text or text == "UWAGI I OBJAŚNIENIA." or re.fullmatch(r"\d+", text):
            continue
        match = re.match(r"^(\d+)\)\s*(.*)$", text)
        if match:
            current = etree.SubElement(div, q("note"), n=match.group(1), type="source")
            current.text = match.group(2)
        elif current is not None:
            current.text = (current.text or "") + " " + text
        else:
            current = etree.SubElement(div, q("note"), type="source")
            current.text = text


def make_document(body_lines: list[str], note_lines: list[str], cards: list[tuple[int, str, str]]) -> etree._ElementTree:
    root = etree.Element(q("TEI"), nsmap={None: TEI, "tei": TEI})
    header = etree.SubElement(root, q("teiHeader"))
    file_desc = etree.SubElement(header, q("fileDesc"))
    title_stmt = etree.SubElement(file_desc, q("titleStmt"))
    etree.SubElement(title_stmt, q("title")).text = "Alcestis — Węclewski (1881), Polish OCR draft"
    etree.SubElement(title_stmt, q("author")).text = "Euripides"
    editor = etree.SubElement(title_stmt, q("editor"), role="translator")
    editor.text = "Zygmunt Węclewski"
    resp = etree.SubElement(title_stmt, q("respStmt"))
    etree.SubElement(resp, q("resp")).text = "OCR extraction, structural encoding, and reference-card alignment"
    etree.SubElement(resp, q("name")).text = "Editorial processing with Codex"
    pub = etree.SubElement(file_desc, q("publicationStmt"))
    etree.SubElement(pub, q("p")).text = "Perseus Multitext, 2026. Public-domain OCR draft."
    source = etree.SubElement(file_desc, q("sourceDesc"))
    bibl = etree.SubElement(source, q("bibl"))
    bibl.text = "Eurypides. Tragedye. Przekład Z. Węclewskiego. Część I. Poznań: Biblioteka Kórnicka, 1881."
    ref = etree.SubElement(source, q("ref"), target="https://hdl.handle.net/2027/hvd.hn4yfm")
    ref.text = "HathiTrust digitization, Harvard copy HN 4YFM"

    encoding = etree.SubElement(header, q("encodingDesc"))
    etree.SubElement(encoding, q("p")).text = (
        "The HathiTrust computer-extracted text is retained as an OCR draft. Page headers and running page numbers are omitted. "
        "Obvious OCR splits in speaker labels and three impossible printed line anchors are normalized; translation wording is otherwise unchanged."
    )
    etree.SubElement(encoding, q("p")).text = (
        "Murray card milestones are transferred through corresponding dramatic turns in the reviewed Donner Alcestis alignment, "
        "with relative placement inside the same matched turn. Edition-local verse numbers are not used for alignment."
    )
    refs = etree.SubElement(encoding, q("refsDecl"), n="CTS")
    cite = etree.SubElement(
        refs,
        q("citeStructure"),
        match="/tei:TEI/tei:text/tei:body/tei:div[@type='translation']//tei:milestone[@unit='card']",
        use="@n",
        unit="card",
    )
    etree.SubElement(cite, q("citeData"), property="urn", use=f"concat('{URN}:', @n)")
    pattern = etree.SubElement(
        refs,
        q("cRefPattern"),
        n="card",
        matchPattern="(.+)",
        replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div[@type='translation']//tei:milestone[@unit='card' and @n='$1'])",
    )
    etree.SubElement(pattern, q("p")).text = "Murray reference-card navigation unit."
    legacy = etree.SubElement(encoding, q("refsDecl"), {f"{{{XML}}}id": "CTS"})
    outer = etree.SubElement(legacy, q("citeStructure"), match="/TEI/text/body", use="@xml:base")
    etree.SubElement(outer, q("citeStructure"), match=".//milestone[@unit='card']", unit="card", use="@n", delim=":", n="chunk")
    revision = etree.SubElement(header, q("revisionDesc"))
    etree.SubElement(revision, q("change"), when="2026-11-22").text = "Created Polish Alcestis OCR draft and aligned it to the perseus-grc2 reference cards."

    text = etree.SubElement(root, q("text"), {f"{{{XML}}}lang": "pol"})
    body = etree.SubElement(
        text,
        q("body"),
        {f"{{{XML}}}base": URN, "n": URN, f"{{{XML}}}lang": "pol"},
    )
    build_body(body, body_lines, cards)
    back = etree.SubElement(text, q("back"))
    build_notes(back, note_lines)
    return etree.ElementTree(root)


def main() -> None:
    args = parse_args()
    raw = args.ocr.read_text(encoding="utf-8")
    body_lines, note_lines = source_slice(raw)
    doc = make_document(body_lines, note_lines, card_map(args.donner))
    if args.greek:
        audit = align_corresp_to_greek(doc, args.greek)
        if audit["unresolved"]:
            raise ValueError(f"Unresolved Alcestis speeches: {audit['unresolved']}")
        relocate_cards_from_corresp(doc, args.greek)
    else:
        realign_document(doc, args.donner)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    doc.write(str(args.output), encoding="UTF-8", xml_declaration=True, pretty_print=True)


if __name__ == "__main__":
    main()
