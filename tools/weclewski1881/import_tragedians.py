#!/usr/bin/env python3
"""Install Węclewski's complete Aeschylus and Sophocles translations."""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
from pathlib import Path

from lxml import etree
from realign_cards import realign_document


SERIES = {
    "aeschylus": {
        "textgroup": "tlg0085",
        "author": "Aeschylus",
        "year": 1873,
        "handle": "loc.ark:/13960/t2b86g421",
        "digitization": "HathiTrust digitization, Library of Congress copy",
        "book": "Tragedye Eschylosa",
        "plays": [
            ("tlg005", "Agamemnon", "## p. 43 (#63)", "## p. 103 (#123)", "## p. 393 (#413)", "## p. 408 (#428)"),
            ("tlg006", "Libation Bearers", "## p. 103 (#123)", "## p. 147 (#167)", "## p. 408 (#428)", "## p. 413 (#433)"),
            ("tlg007", "Eumenides", "## p. 147 (#167)", "## p. 187 (#207)", "## p. 413 (#433)", "## p. 418 (#438)"),
            ("tlg003", "Prometheus Bound", "## p. 201 (#221)", "## p. 243 (#263)", "## p. 418 (#438)", "## p. 420 (#440)"),
            ("tlg004", "Seven Against Thebes", "## p. 251 (#271)", "## p. 293 (#313)", "## p. 420 (#440)", "## p. 424 (#444)"),
            ("tlg002", "Persians", "## p. 301 (#321)", "## p. 341 (#361)", "## p. 424 (#444)", "## p. 426 (#446)"),
            ("tlg001", "Suppliants", "## p. 349 (#369)", "## p. 393 (#413)", "## p. 426 (#446)", "## p. (#451)"),
        ],
    },
    "sophocles": {
        "textgroup": "tlg0011",
        "author": "Sophocles",
        "year": 1875,
        "handle": "hvd.hn2wbv",
        "digitization": "HathiTrust digitization, Harvard copy HN 2WBV",
        "book": "Tragedye Sofoklesa",
        "plays": [
            ("tlg003", "Ajax", "## p. 11 (#47)", "## p. 69 (#105)", "## p. 537 (#575)", "## p. 552 (#590)"),
            ("tlg001", "Trachiniae", "## p. 89 (#125)", "## p. 143 (#179)", "## p. 552 (#590)", "## p. 560 (#598)"),
            ("tlg006", "Philoctetes", "## p. 151 (#187)", "## p. 217 (#253)", "## p. 560 (#598)", "## p. 566 (#604)"),
            ("tlg002", "Antigone", "## p. 227 (#263)", "## p. 282 (#320)", "## p. 566 (#604)", "## p. 573 (#611)"),
            ("tlg004", "Oedipus Tyrannus", "## p. 295 (#333)", "## p. 364 (#402)", "## p. 573 (#611)", "## p. 579 (#617)"),
            ("tlg007", "Oedipus at Colonus", "## p. 375 (#413)", "## p. 457 (#495)", "## p. 579 (#617)", "## p. 585 (#623)"),
            ("tlg005", "Electra", "## p. 469 (#507)", "## p. 535 (#573)", "## p. 585 (#623)", "## p. (#628)"),
        ],
    },
}


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(module)
    return module


def slice_between(raw: str, start: str, end: str) -> list[str]:
    a = raw.index(start)
    b = raw.index(end, a + len(start))
    return raw[a:b].splitlines()


def complete_cards(base, cards: list[tuple[int, str, str]], greek: Path) -> list[tuple[int, str, str]]:
    """Add supplemental canonical cards omitted by an older Donner guide."""
    doc = etree.parse(str(greek))
    labels = [m.get("n") for m in doc.xpath("//t:milestone[@unit='card']", namespaces={"t": base.TEI})]
    present = {label for _, label, _ in cards}
    numeric = sorted({int(m.group()) for label in labels if (m := re.match(r"\d+", label))})
    for label in labels:
        if label in present:
            continue
        match = re.fullmatch(r"(\d+)([a-z]+)", label)
        if not match:
            raise ValueError(f"Cannot infer range for missing canonical card {label}")
        start, suffix = int(match.group(1)), match.group(2)
        following = next(value for value in numeric if value > start)
        cards.append((start, label, f"{label}-{following - 1}{suffix}"))
    return sorted(cards, key=lambda row: (row[0], bool(re.search(r"[a-z]", row[1])), row[1]))


def revise_document(base, doc: etree._ElementTree, cfg: dict, work: str, title: str) -> None:
    ns = {"t": base.TEI}
    year = cfg["year"]
    urn = f"urn:cts:greekLit:{cfg['textgroup']}.{work}.weclewski{year}-pol1"
    ref_urn = f"urn:cts:greekLit:{cfg['textgroup']}.{work}.perseus-grc2"
    doc.xpath("//t:titleStmt/t:title", namespaces=ns)[0].text = f"{title} — Węclewski ({year}), Polish OCR draft"
    doc.xpath("//t:titleStmt/t:author", namespaces=ns)[0].text = cfg["author"]
    doc.xpath("//t:sourceDesc/t:bibl", namespaces=ns)[0].text = (
        f"{cfg['author']}. {title}. In {cfg['book']}, translated by Zygmunt Węclewski. "
        f"Poznań: Biblioteka Kórnicka, {year}."
    )
    source_ref = doc.xpath("//t:sourceDesc/t:ref", namespaces=ns)[0]
    source_ref.set("target", f"https://hdl.handle.net/2027/{cfg['handle']}")
    source_ref.text = cfg["digitization"]
    doc.xpath("//t:revisionDesc/t:change", namespaces=ns)[0].text = (
        f"Created Polish {title} OCR draft and aligned it to the perseus-grc2 reference cards."
    )
    for paragraph in doc.xpath("//t:encodingDesc/t:p", namespaces=ns):
        if "Murray card milestones" in (paragraph.text or ""):
            paragraph.text = (
                f"Perseus reference-card milestones are transferred through corresponding dramatic turns in the reviewed Donner {title} alignment, "
                "with relative placement inside the same matched turn. Edition-local verse numbers are not used for alignment."
            )
    translation = doc.xpath("//t:body/t:div[@type='translation']", namespaces=ns)[0]
    translation.set("n", urn)
    body = doc.xpath("//t:body", namespaces=ns)[0]
    body.set(f"{{{base.XML}}}base", urn)
    for cite_data in doc.xpath("//t:citeData[@property='urn']", namespaces=ns):
        cite_data.set("use", f"concat('{urn}:', @n)")
    for node in doc.xpath("//*[@corresp]", namespaces=ns):
        value = node.get("corresp")
        if value and ":" in value:
            node.set("corresp", ref_urn + ":" + value.rsplit(":", 1)[1])
    old = "https://hdl.handle.net/2027/hvd.hn4yfm?urlappend=%3Bseq="
    new = f"https://hdl.handle.net/2027/{cfg['handle']}?urlappend=%3Bseq="
    for pb in doc.xpath("//t:pb[@facs]", namespaces=ns):
        pb.set("facs", pb.get("facs").replace(old, new))


def add_cts(path: Path, cfg: dict, work: str, title: str) -> None:
    tg, year = cfg["textgroup"], cfg["year"]
    version = f"weclewski{year}-pol1"
    urn = f"urn:cts:greekLit:{tg}.{work}.{version}"
    text = path.read_text(encoding="utf-8")
    if urn in text:
        return
    entry = (
        f'  <ti:translation urn="{urn}" workUrn="urn:cts:greekLit:{tg}.{work}" xml:lang="pol">\n'
        f'    <ti:label xml:lang="eng">Polish (Zygmunt Węclewski, {year}) (OCR draft)</ti:label>\n'
        f'    <ti:description xml:lang="eng">{title} in Zygmunt Węclewski\'s Polish translation. Public-domain HathiTrust OCR with source pages and notes; conservatively aligned to the perseus-grc2 reference cards.</ti:description>\n'
        f'  </ti:translation>\n'
    )
    path.write_text(text.replace("</ti:work>", entry + "</ti:work>"), encoding="utf-8")


def register(registry: dict, cfg: dict, work: str, output: Path) -> None:
    tg, year = cfg["textgroup"], cfg["year"]
    version = f"weclewski{year}-pol1"
    registry[f"{tg}.{work}"]["translations"][version] = {
        "path": str(output),
        "label": f"Polish (Zygmunt Węclewski, {year}) (OCR draft)",
        "class": "polish-text",
        "parse_mode": "poetry_cards",
        "card_anchor": "milestones",
        "source_version": "perseus-grc2",
        "source_certainty": "editorial",
        "source_note": "Reference cards are aligned through corresponding dramatic turns in the reviewed Donner translation, with relative placement inside the same matched turn; edition-local verse numbers are not used for alignment.",
        "require_full_card_coverage": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("series", choices=SERIES)
    parser.add_argument("ocr", type=Path)
    parser.add_argument("grcnewxml", type=Path)
    parser.add_argument("viewer", type=Path)
    parser.add_argument("alcestis_importer", type=Path)
    parser.add_argument("series_importer", type=Path)
    opts = parser.parse_args()
    cfg = SERIES[opts.series]
    base = load(opts.alcestis_importer, "weclewski_alcestis")
    helpers = load(opts.series_importer, "weclewski_series")
    raw = opts.ocr.read_text(encoding="utf-8")
    registry_path = opts.viewer / "work_registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    tg, year = cfg["textgroup"], cfg["year"]
    for work, title, body_start, body_end, notes_start, notes_end in cfg["plays"]:
        version = f"weclewski{year}-pol1"
        base.URN = f"urn:cts:greekLit:{tg}.{work}.{version}"
        base.REF_URN = f"urn:cts:greekLit:{tg}.{work}.perseus-grc2"
        base.ANCHOR_FIXES = {}
        body = slice_between(raw, body_start, body_end)
        notes = slice_between(raw, notes_start, notes_end)
        cast_start = raw.rfind("\nOSOB", raw.index(body_start) - 30000, raw.index(body_start))
        cast = raw[cast_start:raw.index(body_start)] if cast_start >= 0 else ""
        base.SPEAKERS = helpers.speaker_aliases(body, cast)
        donner = Path(registry[f"{tg}.{work}"]["translations"][f"donner{1854 if tg == 'tlg0085' else 1875}-deu1"]["path"])
        greek = Path(registry[f"{tg}.{work}"]["editions"]["perseus-grc2"]["path"])
        cards = complete_cards(base, helpers.cards_for(base, donner, greek), greek)
        doc = base.make_document(body, notes, cards)
        realign_document(doc, donner)
        helpers.repair_structure(base, doc)
        revise_document(base, doc, cfg, work, title)
        directory = opts.grcnewxml / "data" / tg / work
        output = directory / f"{tg}.{work}.{version}.xml"
        doc.write(str(output), encoding="UTF-8", xml_declaration=True, pretty_print=True)
        add_cts(directory / "__cts__.xml", cfg, work, title)
        register(registry, cfg, work, output)
        print(f"{tg}.{work}: {title}: {len(cards)} cards -> {output.name}")
    registry_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
