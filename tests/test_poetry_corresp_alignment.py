from pipeline.parsers.poetry_cards import parse_poetry_cards_tei


INTERVALS = {
    "1": [
        {"book": "1", "card_n": "1", "label": "1-29", "start_line": 1, "end_line": 29},
        {"book": "1", "card_n": "30", "label": "30-59", "start_line": 30, "end_line": 59},
    ]
}


def test_line_corresp_overrides_misleading_native_numbers_and_milestones(tmp_path):
    source = tmp_path / "edition.xml"
    source.write_text(
        '''<TEI xmlns="http://www.tei-c.org/ns/1.0"><text><body><div type="edition">
        <milestone unit="card" n="30"/><sp><speaker>Chorus</speaker>
          <l n="100" corresp="urn:cts:greekLit:tlg0085.tlg007.perseus-grc2:20 urn:cts:greekLit:tlg0085.tlg007.perseus-grc2:21">first colon</l>
        </sp>
        <milestone unit="card" n="1"/>
          <l n="101" corresp="urn:cts:greekLit:tlg0085.tlg007.perseus-grc2:35">second colon</l>
        </div></body></text></TEI>''',
        encoding="utf-8",
    )

    parsed = parse_poetry_cards_tei(
        str(source), INTERVALS, lineno_sigil="D.", line_corresp_anchor=True
    )["1"]

    first = parsed["1-29"]["1"]
    second = parsed["30-59"]["1"]
    assert "Chorus" in first
    assert "first colon" in first
    assert "second colon" not in first
    assert "second colon" in second
    assert 'data-n="100"' in first
    assert 'data-corresp="urn:cts:greekLit:tlg0085.tlg007.perseus-grc2:20 ' \
           'urn:cts:greekLit:tlg0085.tlg007.perseus-grc2:21"' in first

