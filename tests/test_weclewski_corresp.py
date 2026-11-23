from lxml import etree

from tools.weclewski1881.realign_cards import (
    align_corresp_to_greek,
    normalize_speaker,
    relocate_cards_from_corresp,
    set_corresp_sequence,
)


TEI = "http://www.tei-c.org/ns/1.0"
NS = {"t": TEI}


def test_polish_tragedian_roles_match_canonical_greek_roles():
    assert normalize_speaker("Stróż") == normalize_speaker("Φύλαξ")
    assert normalize_speaker("Kapłan") == normalize_speaker("Ἱερεύς")
    assert normalize_speaker("Pan Okrętu") == normalize_speaker("Ἔμπορος")
    assert normalize_speaker("Dziewica 8") == normalize_speaker("Χορός")


def test_bacchae_stichomythia_uses_exact_speech_corresp(tmp_path):
    greek = tmp_path / "tlg0006.tlg017.perseus-grc2.xml"
    greek.write_text(
        f'''<TEI xmlns="{TEI}"><text><body><div type="edition"
        n="urn:cts:greekLit:tlg0006.tlg017.perseus-grc2">
        <sp><speaker>Ἀγαύη</speaker><l n="1280">Greek A</l></sp>
        <sp><speaker>Κάδμος</speaker><l n="1281">Greek K</l></sp>
        </div></body></text></TEI>''', encoding="utf-8")
    polish = etree.ElementTree(etree.fromstring(
        f'''<TEI xmlns="{TEI}"><text><body><div type="translation">
        <sp corresp="urn:cts:x:1280-1329a"><speaker>Agawe</speaker><l>Polish A</l></sp>
        <sp corresp="urn:cts:x:1280-1329a"><speaker>Kadmos</speaker><l>Polish K</l></sp>
        </div></body></text></TEI>'''.encode()))

    audit = align_corresp_to_greek(polish, greek)

    speeches = polish.xpath("//t:sp", namespaces=NS)
    assert audit["unresolved"] == []
    assert speeches[0].get("corresp").endswith(":1280")
    assert speeches[1].get("corresp").endswith(":1281")
    assert speeches[1].xpath("string(.//t:l/@corresp)", namespaces=NS).endswith(":1281")


def test_reviewed_sequence_overrides_card_ranges():
    polish = etree.ElementTree(etree.fromstring(
        f'''<TEI xmlns="{TEI}"><text><body><div type="translation">
        <sp corresp="urn:cts:x:1280-1329a"><speaker>Agawe</speaker><l>Ha! cóż to jest za widok?</l></sp>
        <sp corresp="urn:cts:x:1280-1329a"><speaker>Kadmos</speaker><l>Przypatrz się!</l></sp>
        </div></body></text></TEI>'''.encode()))

    set_corresp_sequence(polish, "urn:cts:greekLit:tlg0006.tlg017.perseus-grc2",
                         "Ha! cóż to jest", ["1280", "1281"])

    speeches = polish.xpath("//t:sp", namespaces=NS)
    assert speeches[0].get("corresp").endswith(":1280")
    assert speeches[1].get("corresp").endswith(":1281")


def test_cards_are_relocated_from_exact_speech_corresp(tmp_path):
    greek = tmp_path / "tlg0006.tlg017.perseus-grc2.xml"
    greek.write_text(
        f'''<TEI xmlns="{TEI}"><text><body><div type="edition">
        <sp><speaker>Ἀγαύη</speaker><l n="1243">A</l></sp>
        <sp><speaker>Κάδμος</speaker><l n="1244">K1</l><l n="1245">K2</l></sp>
        </div></body></text></TEI>''', encoding="utf-8")
    polish = etree.ElementTree(etree.fromstring(
        f'''<TEI xmlns="{TEI}"><text><body><div type="translation">
        <sp corresp="urn:cts:x:1243"><speaker>Agawe</speaker><l>Polish A</l></sp>
        <sp corresp="urn:cts:x:1244-1245"><speaker>Kadmos</speaker><lg>
        <l><milestone unit="card" n="old" corresp="urn:cts:x:1243"/>Polish K1</l>
        <l><milestone unit="card" n="1244" corresp="urn:cts:x:1244-1279"/>Polish K2</l>
        </lg></sp></div></body></text></TEI>'''.encode()))

    audit = relocate_cards_from_corresp(polish, greek)

    card = polish.xpath("//t:milestone[@n='1244']", namespaces=NS)[0]
    assert audit["cards"] == 2
    assert card.getparent().tag == f"{{{TEI}}}sp"
    assert card.xpath("string(following::t:l[1])", namespaces=NS) == "Polish K1"
