#!/usr/bin/env python3
"""Install the remaining Węclewski Euripides translations from Hathi OCR."""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from collections import Counter
from pathlib import Path

from lxml import etree


PLAYS = [
    # work, English title, body page marker, publication year
    ("tlg006", "Andromache", "## p. 69 (#117)", 1881),
    ("tlg017", "Bacchae", "## p. 127 (#175)", 1881),
    ("tlg015", "Phoenician Women", "## p. 197 (#245)", 1881),
    ("tlg007", "Hecuba", "## p. 281 (#329)", 1881),
    ("tlg003", "Medea", "## p. 343 (#391)", 1881),
    ("tlg018", "Iphigenia in Aulis", "## p. 11 (#469)", 1882),
    ("tlg013", "Iphigenia in Tauris", "## p. 95 (#555)", 1882),
    ("tlg016", "Orestes", "## p. 175 (#635)", 1882),
    ("tlg019", "Rhesus", "## p. 263 (#723)", 1882),
    ("tlg001", "Cyclops", "## p. 317 (#777)", 1882),
    ("tlg005", "Hippolytus", "## p. 363 (#823)", 1882),
    ("tlg012", "Electra", "## p. 429 (#889)", 1882),
    ("tlg010", "Ion", "## p. 9 (#965)", 1882),
    ("tlg004", "Children of Heracles", "## p. 95 (#1051)", 1882),
    ("tlg009", "Heracles", "## p. 147 (#1103)", 1882),
    ("tlg011", "Trojan Women", "## p. 217 (#1173)", 1882),
    ("tlg014", "Helen", "## p. 281 (#1237)", 1882),
    ("tlg008", "Suppliant Women", "## p. 365 (#1321)", 1882),
]

GLOBAL_SPEAKERS = {
    "Chór": "Chór",
    "Śpiew chóru": "Chór",
    "Spiew chóru": "Chór",
    "Cały chór": "Chór",
    "Chór cały": "Chór",
    "Przodownik chóru": "Przodownik chóru",
    "Przodownik chór u": "Przodownik chóru",
    "Przodownica chóru": "Przodownica chóru",
    "Przodownica chór u": "Przodownica chóru",
    "Półchóru I": "Półchóru I",
    "Półchóru II": "Półchóru II",
    "Goniec": "Goniec",
    "Sługa": "Sługa",
    "Służebnica": "Służebnica",
    "Mamka": "Mamka",
    "Mam ka": "Mamka",
    "Ma mka": "Mamka",
    "Pedagog": "Pedagog",
    "Starzec": "Starzec",
    "Starze c": "Starzec",
    "Staruszka": "Staruszka",
    "Pasterz": "Pasterz",
}

SKIP_HEADINGS = {
    "strofa", "antistrofa", "epodos", "system", "prolog", "parodos",
    "epejsodion", "stasimon", "exodos", "kommos", "osoby", "rzecz",
}


def args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("ocr", type=Path)
    p.add_argument("grcnewxml", type=Path)
    p.add_argument("viewer", type=Path)
    p.add_argument("alcestis_importer", type=Path)
    return p.parse_args()


def load_base(path: Path):
    spec = importlib.util.spec_from_file_location("weclewski_alcestis", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(module)
    return module


def norm(text: str) -> str:
    return "".join(ch.lower() for ch in text if ch.isalpha())


def base_label(text: str) -> str:
    text = re.sub(r"\s*\([^)]*\)\s*$", "", text.strip())
    return text.rstrip(".,").strip()


def source_parts(raw: str, body_marker: str) -> tuple[list[str], list[str], str]:
    body_start = raw.index(body_marker)
    notes_match = re.search(r"\nUWAGI I OBJA[^\n]*\n", raw[body_start:])
    if not notes_match:
        raise ValueError(f"No notes heading after {body_marker}")
    notes_start = body_start + notes_match.start() + 1
    notes_end = len(raw)
    page_matches = list(re.finditer(r"^## p\.[^\n]*$", raw[notes_start:], re.M))
    for i, match in enumerate(page_matches):
        start = notes_start + match.start()
        end = notes_start + (page_matches[i + 1].start() if i + 1 < len(page_matches) else len(raw) - notes_start)
        page = raw[start:end]
        title_line = any(
            re.fullmatch(r"(?:[IVXLC]+\.\s+)?[A-ZĄĆĘŁŃÓŚŹŻ][A-ZĄĆĘŁŃÓŚŹŻÉ ]{4,}\.?", line.strip())
            and not line.strip().startswith(("UWAGI", "PORZĄDEK"))
            for line in page.splitlines()
        )
        if title_line or "PORZĄDEK I WYKAZ" in page or "Nakladem Biblioteki" in page:
            notes_end = start
            break
    cast_start = raw.rfind("\nOSOB", max(0, body_start - 30000), body_start)
    cast = raw[cast_start:body_start] if cast_start >= 0 else ""
    return raw[body_start:notes_start].splitlines(), raw[notes_start:notes_end].splitlines(), cast


def speaker_aliases(body: list[str], cast: str) -> dict[str, str]:
    cast_names: dict[str, str] = {}
    for line in cast.splitlines():
        text = line.strip()
        match = re.match(r"^([A-ZĄĆĘŁŃÓŚŹŻ][A-ZĄĆĘŁŃÓŚŹŻÉ ]+?)(?:,|\.|$)", text)
        if not match:
            continue
        name = " ".join(match.group(1).split()).title()
        cast_names[norm(name)] = name
        first = name.split()[0]
        cast_names.setdefault(norm(first), first)

    candidates = []
    for line in body:
        text = line.strip()
        if not text or len(text) > 55 or text.startswith(("(", "##", "[")):
            continue
        label = base_label(text)
        if not label or not label[0].isupper() or not text.endswith((".", ",", ")")):
            continue
        if label.split()[0].lower().rstrip(".") in SKIP_HEADINGS:
            continue
        candidates.append(label)
    counts = Counter(norm(x) for x in candidates)
    aliases = dict(GLOBAL_SPEAKERS)
    global_norm = {norm(k): v for k, v in GLOBAL_SPEAKERS.items()}
    for label in candidates:
        key = norm(label)
        if key in global_norm:
            aliases[label] = global_norm[key]
        elif key in cast_names:
            aliases[label] = cast_names[key]
        elif counts[key] >= 2 and len(label.split()) <= 4:
            aliases[label] = label
    return aliases


def alignment_path(grcnewxml: Path, viewer_registry: dict, work: str) -> Path:
    translations = viewer_registry[f"tlg0006.{work}"]["translations"]
    donner = next((v["path"] for k, v in translations.items() if k.startswith("donner")), None)
    if donner:
        return Path(donner)
    return Path(translations["potter1781-eng1"]["path"])


def cards_for(base, alignment: Path, greek: Path) -> list[tuple[int, str, str]]:
    doc = etree.parse(str(alignment))
    milestones = doc.xpath("//tei:milestone[@unit='card']", namespaces=base.NS)
    if milestones and all(m.get("corresp") for m in milestones):
        return base.card_map(alignment)
    greek_doc = etree.parse(str(greek))
    greek_milestones = greek_doc.xpath("//tei:milestone[@unit='card']", namespaces=base.NS)
    starts = [m.get("n") for m in greek_milestones]
    numeric_lines = []
    for line in greek_doc.xpath("//tei:l[@n]", namespaces=base.NS):
        match = re.match(r"\d+", line.get("n"))
        if match:
            numeric_lines.append(int(match.group()))
    last_line = max(numeric_lines)
    ranges = {}
    for i, start in enumerate(starts):
        if i + 1 < len(starts) and start.isdigit() and starts[i + 1].isdigit():
            ranges[start] = f"{start}-{int(starts[i + 1]) - 1}"
        else:
            ranges[start] = f"{start}-{last_line}"
    if milestones and not any(m.get("corresp") for m in milestones):
        return [(int(start), start, ranges[start]) for start in starts if start.isdigit()]
    result = []
    for milestone in milestones:
        following = milestone.xpath("following::tei:l[1]", namespaces=base.NS)
        match = re.match(r"\d+", following[0].get("n", "")) if following else None
        if match:
            label = milestone.get("n")
            result.append((int(match.group()), label, ranges[label]))
    return result


def repair_structure(base, doc: etree._ElementTree) -> None:
    ns = {"t": base.TEI}
    translation = doc.xpath("//t:body/t:div[@type='translation']", namespaces=ns)[0]
    first_ref = translation.xpath("string(.//t:milestone[@unit='card'][1]/@corresp)", namespaces=ns)
    active_ref = first_ref
    for node in translation.iter():
        if node.tag == base.q("milestone") and node.get("unit") == "card":
            active_ref = node.get("corresp")
        elif node.tag == base.q("sp") and not node.get("corresp"):
            node.set("corresp", active_ref)
    # Avoid empty cards when an OCR anchor jump opens two sibling milestones.
    for second in list(translation.xpath(".//t:milestone[@unit='card'][preceding-sibling::*[1][self::t:milestone]]", namespaces=ns)):
        parent = second.getparent()
        following = second.getnext()
        while following is not None and following.tag != base.q("lg"):
            following = following.getnext()
        if following is not None and following.xpath(".//t:l", namespaces=ns):
            parent.remove(second)
            following.addnext(second)
    # If Węclewski omits a reference card (usually an interpolated epilogue),
    # represent the absence explicitly instead of fabricating translation.
    ordered = list(translation.iter())
    milestone_positions = [i for i, node in enumerate(ordered) if node.tag == base.q("milestone") and node.get("unit") == "card"]
    for pos_index, position in enumerate(milestone_positions):
        end = milestone_positions[pos_index + 1] if pos_index + 1 < len(milestone_positions) else len(ordered)
        if not any(node.tag == base.q("l") for node in ordered[position + 1:end]):
            milestone = ordered[position]
            lg = etree.Element(base.q("lg"))
            line = etree.SubElement(lg, base.q("l"), type="editorial-gap")
            etree.SubElement(line, base.q("gap"), reason="omitted")
            milestone.addnext(lg)


def revise_header(base, doc: etree._ElementTree, title: str, year: int, work: str) -> None:
    ns = {"t": base.TEI}
    doc.xpath("//t:titleStmt/t:title", namespaces=ns)[0].text = f"{title} — Węclewski ({year}), Polish OCR draft"
    doc.xpath("//t:sourceDesc/t:bibl", namespaces=ns)[0].text = (
        f"Euripides. {title}. In Tragedye Eurypidesa, translated by Zygmunt Węclewski. "
        f"Poznań: Biblioteka Kórnicka, {year}."
    )
    doc.xpath("//t:revisionDesc/t:change", namespaces=ns)[0].text = (
        f"Created Polish {title} OCR draft and aligned it to the perseus-grc2 reference cards."
    )
    div = doc.xpath("//t:body/t:div[@type='translation']", namespaces=ns)[0]
    div.set("n", base.URN)


def add_cts_metadata(path: Path, work: str, title: str, year: int) -> None:
    version = f"weclewski{year}-pol1"
    urn = f"urn:cts:greekLit:tlg0006.{work}.{version}"
    text = path.read_text(encoding="utf-8")
    if urn in text:
        return
    entry = (
        f'  <ti:translation urn="{urn}" workUrn="urn:cts:greekLit:tlg0006.{work}" xml:lang="pol">\n'
        f'    <ti:label xml:lang="eng">Polish (Zygmunt Węclewski, {year}) (OCR draft)</ti:label>\n'
        f'    <ti:description xml:lang="eng">{title} in Zygmunt Węclewski\'s Polish translation. Public-domain HathiTrust OCR with source pages and notes; conservatively aligned to the Murray perseus-grc2 reference cards.</ti:description>\n'
        f'  </ti:translation>\n'
    )
    path.write_text(text.replace("</ti:work>", entry + "</ti:work>"), encoding="utf-8")


def register(registry: dict, work: str, year: int, output: Path) -> None:
    version = f"weclewski{year}-pol1"
    registry[f"tlg0006.{work}"]["translations"][version] = {
        "path": str(output),
        "label": f"Polish (Zygmunt Węclewski, {year}) (OCR draft)",
        "class": "polish-text",
        "parse_mode": "poetry_cards",
        "card_anchor": "milestones",
        "source_version": "perseus-grc2",
        "source_certainty": "editorial",
        "source_note": "Murray card alignment transferred conservatively from the reviewed Donner alignment (Potter for Rhesus); source line numbers are not treated as Murray line numbers.",
        "require_full_card_coverage": True,
    }


def main() -> None:
    opts = args()
    base = load_base(opts.alcestis_importer)
    raw = opts.ocr.read_text(encoding="utf-8")
    registry_path = opts.viewer / "work_registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    for work, title, marker, year in PLAYS:
        version = f"weclewski{year}-pol1"
        base.URN = f"urn:cts:greekLit:tlg0006.{work}.{version}"
        base.REF_URN = f"urn:cts:greekLit:tlg0006.{work}.perseus-grc2"
        base.ANCHOR_FIXES = {}
        body, notes, cast = source_parts(raw, marker)
        base.SPEAKERS = speaker_aliases(body, cast)
        alignment = alignment_path(opts.grcnewxml, registry, work)
        greek = Path(registry[f"tlg0006.{work}"]["editions"]["perseus-grc2"]["path"])
        cards = cards_for(base, alignment, greek)
        doc = base.make_document(body, notes, cards)
        repair_structure(base, doc)
        revise_header(base, doc, title, year, work)
        directory = opts.grcnewxml / "data" / "tlg0006" / work
        output = directory / f"tlg0006.{work}.{version}.xml"
        doc.write(str(output), encoding="UTF-8", xml_declaration=True, pretty_print=True)
        add_cts_metadata(directory / "__cts__.xml", work, title, year)
        register(registry, work, year, output)
        print(f"{work}: {title}: {len(cards)} cards -> {output.name}")
    registry_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
