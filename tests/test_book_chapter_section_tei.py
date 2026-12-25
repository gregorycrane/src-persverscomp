from pipeline.parsers.book_chapter_section import parse_book_chapter_section_tei


def test_preserves_pages_verse_quotes_and_linked_footnotes(tmp_path):
    source = tmp_path / "seneca.xml"
    source.write_text(
        '''<TEI xmlns="http://www.tei-c.org/ns/1.0"><text><body>
        <div type="translation"><div type="textpart" subtype="book" n="1">
        <div type="textpart" subtype="chapter" n="2">
        <div type="textpart" subtype="section" n="1">
        <p>Prose<ref type="footnote" n="1" target="#fn1">1</ref>.</p>
        <quote type="verse"><l>First line</l><l>Second line</l></quote>
        <note type="footnote" xml:id="fn1">The note text.</note>
        <pb n="242" facs="https://example.org/page/242"/>
        <p>Continuation.</p>
        </div></div></div></div></body></text></TEI>''',
        encoding="utf-8",
    )

    rendered = parse_book_chapter_section_tei(str(source))["1"]["2"]["1"]

    assert "Prose" in rendered and "Continuation" in rendered
    assert "First line" in rendered and "Second line" in rendered
    assert "The note text." in rendered
    assert "tei-page-break" in rendered and "page/242" in rendered
    assert 'data-note="The note text."' in rendered
    assert '<span class="note">' not in rendered
