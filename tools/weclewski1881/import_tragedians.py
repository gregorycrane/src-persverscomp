#!/usr/bin/env python3
"""Install Węclewski's complete Aeschylus and Sophocles translations."""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
from pathlib import Path

from lxml import etree
from realign_cards import align_corresp_to_greek, relocate_cards_from_corresp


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


# Manually reviewed exceptions to the monotonic dramatic-turn alignment.
# Keys are target speech indices and values are exact perseus-grc2 passages.
TRAGEDIAN_CORRESP_OVERRIDES: dict[tuple[str, str], dict[int, str]] = {
    # Persians: Węclewski keeps Darius' apparition and the surrounding
    # choral invocation in fewer turns than the canonical Greek edition.
    ("aeschylus", "tlg002"): {
        48: "623-680",
        49: "681-693",
        50: "694-696",
        51: "697-699",
    },
    # Seven Against Thebes: the Polish edition divides the opening parodos
    # among twelve named maidens and later divides the chorus/Eteocles lyric
    # differently.  These ordered spans follow textual progress through the
    # corresponding canonical passages; they do not reuse printed lineation.
    ("aeschylus", "tlg004"): {
        3: "78-84", 4: "85-88", 5: "89-92", 6: "93-95",
        7: "96-97", 8: "98", 9: "100-102", 10: "103-105",
        11: "106-109", 12: "110-111", 13: "112-116",
        14: "117-121", 15: "122-123", 16: "124-127",
        17: "128-129", 18: "130-136", 19: "140-141",
        20: "142-146", 21: "147-150", 22: "151-155",
        23: "156-157", 24: "158-161", 25: "162-180",
        43: "288-289", 44: "290", 45: "291-292", 46: "293",
        47: "294-295", 48: "296-297", 49: "298-300",
        50: "301-302", 51: "303", 52: "304-305",
        53: "306-307", 54: "308", 55: "309-323",
        56: "324-374",
    },
    # Agamemnon: twelve individual elders debate after the murder where the
    # canonical file has two chorus turns; the following kommos is divided
    # differently between Clytemnestra and four chorus sections.
    ("aeschylus", "tlg005"): {
        142: "1346-1347", 143: "1348-1349", 144: "1350-1351",
        145: "1352-1355", 146: "1356-1357", 147: "1358-1359",
        148: "1360-1361", 149: "1362-1363", 150: "1364-1365",
        151: "1366-1367", 152: "1368-1369", 153: "1370-1371",
        154: "1372-1398", 155: "1399-1400", 156: "1401-1406",
        157: "1407-1411", 158: "1412-1425", 159: "1426-1430",
        160: "1431-1461", 161: "1462-1474", 162: "1475-1480",
        163: "1481-1512", 164: "1513-1520", 165: "1521-1529b",
        166: "1530-1566", 167: "1567-1576", 168: "1577-1611",
    },
}

# Card-level placement exceptions within a correctly aligned translated turn.
TRAGEDIAN_CARD_LINE_OVERRIDES: dict[tuple[str, str], dict[str, int]] = {}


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


def dramatic_body(lines: list[str]) -> tuple[list[str], str]:
    """Remove title/cast front matter without losing its speaker vocabulary."""
    cast_index = next(
        (i for i, line in enumerate(lines) if line.strip().startswith("OSOB")),
        None,
    )
    if cast_index is None:
        raise ValueError("No dramatis personae heading in play front matter")
    dramatic_index = next(
        (
            i
            for i, line in enumerate(lines[cast_index + 1 :], cast_index + 1)
            if line.strip().startswith(("(", "{"))
            and re.search(
                r"(?:\bw\s*\.|wst[eę]p|prolog|preleg|parodos)",
                line,
                re.IGNORECASE,
            )
        ),
        None,
    )
    if dramatic_index is None:
        raise ValueError("No opening prologue/parodos marker after cast")
    page_index = max(
        (i for i in range(dramatic_index) if lines[i].startswith("## p.")),
        default=0,
    )
    cast = "\n".join(lines[cast_index:dramatic_index])
    return [lines[page_index], *lines[dramatic_index:]], cast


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
                f"Perseus reference-card milestones are placed from exact dramatic-turn correspondences to the perseus-grc2 {title} edition, "
                "with relative placement inside a matched turn only when that turn spans a card boundary. Edition-local verse numbers are not used for alignment."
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
        f'    <ti:description xml:lang="eng">{title} in Zygmunt Węclewski\'s Polish translation. Public-domain OCR with source pages and notes; directly aligned by dramatic correspondence to the perseus-grc2 reference cards.</ti:description>\n'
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
        "source_note": "Reference cards are placed from exact dramatic-turn correspondences to perseus-grc2, with relative placement only inside a matched turn that spans a card boundary; edition-local verse numbers are not used for alignment.",
        "require_full_card_coverage": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("series", choices=SERIES)
    parser.add_argument("--work", choices=[f"tlg{i:03d}" for i in range(1, 8)])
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
        if opts.work and work != opts.work:
            continue
        version = f"weclewski{year}-pol1"
        base.URN = f"urn:cts:greekLit:{tg}.{work}.{version}"
        base.REF_URN = f"urn:cts:greekLit:{tg}.{work}.perseus-grc2"
        base.ANCHOR_FIXES = {}
        body, cast = dramatic_body(slice_between(raw, body_start, body_end))
        notes = slice_between(raw, notes_start, notes_end)
        base.SPEAKERS = helpers.speaker_aliases(body, cast)
        donner = Path(registry[f"{tg}.{work}"]["translations"][f"donner{1854 if tg == 'tlg0085' else 1875}-deu1"]["path"])
        greek = Path(registry[f"{tg}.{work}"]["editions"]["perseus-grc2"]["path"])
        cards = complete_cards(base, helpers.cards_for(base, donner, greek), greek)
        doc = base.make_document(body, notes, cards)
        helpers.repair_structure(base, doc)
        key = (opts.series, work)
        corresp_audit = align_corresp_to_greek(
            doc,
            greek,
            overrides=TRAGEDIAN_CORRESP_OVERRIDES.get(key),
        )
        if corresp_audit["unresolved"]:
            raise ValueError(f"Unresolved {work} speeches: {corresp_audit['unresolved']}")
        relocate_cards_from_corresp(
            doc,
            greek,
            line_overrides=TRAGEDIAN_CARD_LINE_OVERRIDES.get(key),
        )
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
