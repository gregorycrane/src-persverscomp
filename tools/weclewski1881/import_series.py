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
from unidecode import unidecode
from realign_cards import (
    align_corresp_to_greek,
    relocate_cards_from_corresp,
)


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

# Manually audited against tlg0006.tlg017.perseus-grc2.  These are Greek
# passage correspondences, not Węclewski's printed numbers or viewer cards.
BACCHAE_CORRESP_OVERRIDES = {
    # Consolidated choral odes and messenger entrance.
    1: "64-169", 23: "370-432", 24: "434-450", 75: "519-575",
    # The earthquake lyric is divided among half-choruses in Węclewski.
    79: "582-584", 80: "585-590", 81: "590", 82: "591-593",
    83: "594-595", 84: "596-599", 85: "600-603",
    # Węclewski gives the line corresponding to 652 to Pentheus.
    99: "652",
    # Three canonical stanzas are a single Polish chorus turn.
    160: "862-911",
    # OCR/source typography combines alternating Pentheus/Dionysus lines.
    187: "968-969", 188: "969b-970", 189: "970b", 191: "977-1023",
    # The Agave/chorus lyric has divisions different from Murray's Greek.
    215: "1179b", 216: "1180", 217: "1180", 218: "1181",
    219: "1181b", 220: "1182", 221: "1182b-1183", 222: "1183",
    223: "1184", 224: "1184b", 225: "1185-1187", 226: "1188",
    227: "1189-1191", 228: "1192", 229: "1193", 230: "1193b",
    231: "1194", 232: "1195", 233: "1195b", 234: "1196",
    235: "1196", 236: "1197-1197b", 237: "1198",
    238: "1198b-1199", 239: "1199", 240: "1200-1215",
    # Węclewski assigns the alternating appeal to Agave rather than Cadmus.
    289: "1344", 291: "1346", 293: "1348",
    # This Polish Cadmus turn corresponds to Dionysus 1377-1378.
    307: "1377-1378",
}

# Reviewed exceptions where Węclewski divides or combines dramatic turns
# differently from the canonical Perseus Greek.  All values are canonical
# Greek passages; the dictionary keys are generated Polish speech indices.
EURIPIDES_CORRESP_OVERRIDES = {
    "tlg001": {
        198: "637", 199: "638-639", 200: "638-639", 201: "640",
        202: "640b-641", 203: "642", 204: "643-648", 205: "649-653",
        206: "654-655", 207: "656-662", 208: "663", 209: "664",
        210: "665-668", 211: "669", 212: "669b", 213: "670",
        214: "670b", 215: "671-672", 216: "672b", 217: "673-674",
        218: "673b", 219: "674b", 220: "675", 221: "675b-677",
        222: "678", 223: "679", 224: "680-681", 225: "681b",
        226: "682", 227: "682b", 228: "682c-683", 229: "683b-684",
        230: "684b", 231: "685", 232: "685b-686", 233: "686b",
        234: "687", 235: "688", 236: "689", 237: "689b-690",
        238: "691", 239: "692-695", 240: "696-700", 241: "701-703",
        242: "704-707", 243: "708-709",
    },
    "tlg003": {173: "1116-1120", 174: "1121-1123"},
    "tlg006": {153: "957-986"},
    "tlg008": {
        104: "598-606", 105: "598-606", 106: "598-606", 107: "598-606",
        108: "598-606", 109: "608-617", 110: "608-617", 111: "608-617",
        112: "608-617", 113: "618-625", 114: "618-625", 115: "618-625",
        116: "618-625", 117: "626-633", 118: "626-633", 119: "626-633",
        120: "626-633", 121: "634-640", 122: "641-643", 123: "644-646",
        124: "647-649", 125: "650-730", 126: "731-733", 127: "734-751",
        128: "752-753", 129: "754", 130: "755", 131: "756", 132: "757",
        133: "758", 134: "759", 135: "760", 136: "761", 137: "762",
        138: "763-763a", 139: "764", 140: "765", 141: "766", 142: "767",
        143: "768", 144: "769", 145: "770",
        225: "1146-1147", 226: "1146-1149", 227: "1147b-1149",
        228: "1150-1153", 229: "1154", 230: "1155-1156",
    },
    "tlg009": {
        0: "1-59", 93: "735-748", 94: "735-748", 95: "735-748",
        96: "735-748", 97: "750", 98: "751-753a", 99: "754",
        100: "755-762", 101: "755-762", 102: "763-821",
    },
    "tlg010": {
        9: "205-218", 10: "205-218", 11: "205-218", 12: "205-218",
        13: "219-221", 532: "1617", 533: "1617b", 534: "1618",
    },
    "tlg011": {0: "1-47"},
    "tlg012": {
        228: "771-773", 229: "771-773", 244: "959-961", 245: "962",
        246: "963", 247: "964", 248: "965-966", 249: "965-966",
    },
    "tlg014": {
        82: "330-334", 83: "335-337", 84: "338-339", 85: "340-345",
        86: "346-347", 87: "348-359a", 88: "348-361", 89: "348-385",
        187: "646-647",
    },
    "tlg016": {
        350: "1235b", 351: "1236", 352: "1237", 353: "1237b",
        354: "1238", 355: "1239", 431: "1525-1525b", 432: "1525c",
        433: "1526", 434: "1526b", 435: "1527-1536",
        436: "1537-1548", 437: "1537-1548", 438: "1537-1548",
        439: "1537-1548", 440: "1549-1553",
    },
    "tlg018": {
        267: "1015-1023", 268: "1024-1027", 269: "1028-1032",
        270: "1033-1035", 388: "1466b-1473",
    },
    "tlg019": {
        108: "527-545", 109: "527-545", 110: "527-545", 111: "527-545",
        112: "527-545", 113: "527-545", 114: "547-564", 115: "547-564",
        116: "547-564", 117: "547-564", 118: "547-564", 119: "547-564",
        153: "675-682", 154: "683", 155: "684-685", 156: "685b",
        157: "685b", 158: "686", 166: "692-709", 167: "692-709",
        168: "692-709", 169: "692-709", 170: "692-709", 171: "692-709",
        172: "692-709", 173: "692-709", 174: "692-709", 175: "710-727",
        176: "710-727", 177: "710-727", 178: "710-727", 179: "710-727",
        180: "710-727", 181: "710-727", 182: "710-727", 183: "710-727",
        184: "728", 185: "729-730", 186: "731-732", 187: "732b",
        188: "733-735", 189: "736-737", 190: "738-744", 191: "745-746",
        192: "747-753", 193: "754-755", 194: "756-803", 195: "804-807",
    },
}

# Canonical card openings that fall inside long Węclewski speeches.  These
# indices were reviewed against the Greek wording, not calculated from either
# edition's printed line numbers.
BACCHAE_CARD_LINE_OVERRIDES = {
    "43": 48, "73": 12, "88": 26, "105": 40, "120": 52, "135": 64,
    "298": 33, "386": 16, "402": 32, "417": 50, "537": 16, "556": 32,
    "728": 51, "882": 22, "902": 45, "997": 24, "1017": 48,
    "1084": 46, "1114": 76,
}

EURIPIDES_CARD_LINE_OVERRIDES = {
    # IA's canonical XML preserves the displaced opening sequence 0, 80, 1.
    # All three windows begin at Węclewski's opening Agamemnon turn.
    "tlg018": {"0": 0, "80": 0, "1": 0},
}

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
    "Chóru dział I": "Chór",
    "Chóru dział II": "Chór",
    "Chóru dział III": "Chór",
    "Chóru dział IV": "Chór",
    "Chór służebnic": "Chór",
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
    p.add_argument("--work", choices=[work for work, *_ in PLAYS])
    return p.parse_args()


def load_base(path: Path):
    spec = importlib.util.spec_from_file_location("weclewski_alcestis", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(module)
    return module


def norm(text: str) -> str:
    return "".join(ch.lower() for ch in unidecode(text) if ch.isalpha())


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
        label_key = norm(label)
        if (
            label.split()[0].lower().rstrip(".") in SKIP_HEADINGS
            or re.match(r"^(?:s[tl]ro(?:fa|ia|la|ta)|antis[tl]ro(?:fa|ia|la|ta))", label_key)
            or re.match(r"^(?:epodos|system|prolog|parodos|epejsodion|stasimon|exodos|kommos)", label_key)
        ):
            continue
        candidates.append(label)
    counts = Counter(norm(x) for x in candidates)
    aliases = dict(GLOBAL_SPEAKERS)
    global_norm = {norm(k): v for k, v in GLOBAL_SPEAKERS.items()}
    for label in candidates:
        key = norm(label)
        if key.startswith("chorudzial"):
            aliases[label] = "Chór"
        elif key in global_norm:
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
    body = doc.xpath("//t:text/t:body", namespaces=ns)[0]
    body.set("n", base.URN)
    body.set("{http://www.w3.org/XML/1998/namespace}lang", "pol")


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
    source_note = (
        "Aligned directly to perseus-grc2 dramatic turns with exact @corresp passages; "
        "combined odes, divided half-choruses, and differently attributed exchanges are "
        "represented explicitly. Edition-local verse numbers are not used as shared anchors."
    )
    registry[f"tlg0006.{work}"]["translations"][version] = {
        "path": str(output),
        "label": f"Polish (Zygmunt Węclewski, {year}) (OCR draft)",
        "class": "polish-text",
        "parse_mode": "poetry_cards",
        "card_anchor": "milestones",
        "source_version": "perseus-grc2",
        "source_certainty": "editorial",
        "source_note": source_note,
        "require_full_card_coverage": True,
    }


def main() -> None:
    opts = args()
    base = load_base(opts.alcestis_importer)
    raw = opts.ocr.read_text(encoding="utf-8")
    registry_path = opts.viewer / "work_registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    for work, title, marker, year in PLAYS:
        if opts.work and work != opts.work:
            continue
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
        overrides = (
            BACCHAE_CORRESP_OVERRIDES
            if work == "tlg017"
            else EURIPIDES_CORRESP_OVERRIDES.get(work, {})
        )
        corresp_audit = align_corresp_to_greek(doc, greek, overrides=overrides)
        if corresp_audit["unresolved"]:
            raise ValueError(f"Unresolved {work} speeches: {corresp_audit['unresolved']}")
        relocate_cards_from_corresp(
            doc,
            greek,
            line_overrides=(
                BACCHAE_CARD_LINE_OVERRIDES
                if work == "tlg017"
                else EURIPIDES_CARD_LINE_OVERRIDES.get(work)
            ),
        )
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
