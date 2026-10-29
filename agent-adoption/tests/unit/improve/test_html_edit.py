import json

from agent_adoption.improve.html_edit import (
    SUMMARY_ID,
    insert_at_body_start,
    insert_in_head,
    jsonld_script,
    meta_description_tag,
    summary_section,
)


def test_fragments_go_after_body_and_before_head_end_leaving_the_rest() -> None:
    page = '<html><head><title>t</title></head><body class="x"><p>a</p></body></html>'
    assert insert_at_body_start(page, "<i>F</i>") == (
        '<html><head><title>t</title></head><body class="x">\n<i>F</i>\n<p>a</p></body></html>'
    )
    assert insert_in_head(page, "<meta>") == (
        '<html><head><title>t</title><meta>\n</head><body class="x"><p>a</p></body></html>'
    )


def test_fragments_without_body_or_head() -> None:
    assert insert_at_body_start("<html><p>a</p></html>", "F") == "<html>\nF\n<p>a</p></html>"
    assert insert_in_head("<p>a</p>", "F") == "F\n<p>a</p>"


def test_values_are_escaped() -> None:
    section = summary_section([("<b>", "a & b")], 'say "hi"')
    assert f'id="{SUMMARY_ID}"' in section
    assert "<th>&lt;b&gt;</th><td>a &amp; b</td>" in section and "say &quot;hi&quot;" in section
    assert meta_description_tag('a"b') == '<meta name="description" content="a&quot;b">'
    script = jsonld_script({"name": "</script><b>"})
    assert "</script><b>" not in script.removesuffix("</script>")
    assert json.loads(script.split(">", 1)[1].removesuffix("</script>"))["name"] == "</script><b>"
    assert summary_section([]).count("<table>") == 0
