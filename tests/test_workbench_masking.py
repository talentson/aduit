"""外发脱敏纯转换层：不接触案卷或导出目录，不回显命中原文。"""
from __future__ import annotations

import io
import zipfile

from docx import Document

from app.workbench_case.masking import (
    RULE_VERSION,
    MaskingConversionError,
    mask_csv,
    mask_docx,
    mask_text,
)


def test_masks_pii_next_to_chinese_text_and_resolves_overlaps():
    source = "联系电话：13812345678。身份证号11010519491231002X；邮箱a@example.com。"
    result = mask_text(source)

    assert "13812345678" not in result.text
    assert "11010519491231002X" not in result.text
    assert "a@example.com" not in result.text
    assert result.counts == {"phone": 1, "id_card": 1, "email": 1}
    assert result.rule_version == RULE_VERSION
    assert "13812345678" not in repr(result)
    assert "11010519491231002X" not in repr(result)


def test_partial_overlap_masks_the_whole_union_without_leaking_a_suffix():
    result = mask_text("电话13812345678", extra_terms=["电话138"])

    assert "13812345678" not in result.text
    assert "12345678" not in result.text
    assert "电话138" not in result.text
    assert result.text.count("已脱敏") == 1


def test_bank_card_requires_luhn_and_custom_terms_are_not_echoed():
    valid_card = "6222021234567890123"
    # 选定一个通过 Luhn 的合成卡号，避免把任意长数字误当银行卡。
    for last in range(10):
        candidate = valid_card[:-1] + str(last)
        digits = [int(char) for char in candidate]
        checksum = 0
        parity = len(digits) % 2
        for index, digit in enumerate(digits):
            if index % 2 == parity:
                digit *= 2
                if digit > 9:
                    digit -= 9
            checksum += digit
        if checksum % 10 == 0:
            valid_card = candidate
            break

    result = mask_text(
        f"卡号 {valid_card}；合同号 HT-2026-000123456789；联系人 张三。",
        extra_terms=["张三"],
    )

    assert valid_card not in result.text
    assert "HT-2026-000123456789" in result.text
    assert "张三" not in result.text
    assert sum(result.counts.values()) >= 1
    assert result.counts.get("custom_term") == 1
    assert "张三" not in repr(result)


def test_csv_preserves_rows_columns_and_utf8_bom():
    raw = (
        "证据编号,来源,说明\r\n"
        "ZJ-001,合成单位,电话13812345678\r\n"
        "ZJ-002,第二个来源,无敏感信息\r\n"
    ).encode("utf-8-sig")

    output, stats = mask_csv(raw, extra_terms=["合成单位"])

    assert output.startswith(b"\xef\xbb\xbf")
    text = output.decode("utf-8-sig")
    assert "13812345678" not in text
    assert "合成单位" not in text
    assert text.count("ZJ-001") == 1
    rows = list(__import__("csv").reader(io.StringIO(text)))
    assert len(rows) == 3
    assert all(len(row) == 3 for row in rows)
    assert stats.counts["custom_term"] == 1


def test_docx_masks_body_table_header_and_core_author():
    document = Document()
    document.core_properties.author = "张三"
    document.core_properties.last_modified_by = "李四"
    paragraph = document.add_paragraph("联系电话：")
    paragraph.add_run("138")
    paragraph.add_run("1234")
    paragraph.add_run("5678")
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "身份证 11010519491231002X"
    header = document.sections[0].header.paragraphs[0]
    header.text = "邮箱 a@example.com"
    buffer = io.BytesIO()
    document.save(buffer)

    output, stats = mask_docx(buffer.getvalue(), extra_terms=["项目代号甲"])

    reopened = Document(io.BytesIO(output))
    body = "\n".join(paragraph.text for paragraph in reopened.paragraphs)
    table_text = "\n".join(cell.text for table in reopened.tables for row in table.rows for cell in row.cells)
    header_text = "\n".join(paragraph.text for paragraph in reopened.sections[0].header.paragraphs)
    assert "13812345678" not in body
    assert "11010519491231002X" not in table_text
    assert "a@example.com" not in header_text
    assert reopened.core_properties.author in ("", None)
    assert reopened.core_properties.last_modified_by in ("", None)
    assert stats.total >= 3
    with zipfile.ZipFile(io.BytesIO(output)) as package:
        core = package.read("docProps/core.xml").decode("utf-8")
        assert "张三" not in core
        assert "李四" not in core


def test_csv_neutralizes_formula_cells_without_changing_column_count():
    raw = "编号,说明,金额\nZJ-001,=HYPERLINK(\"https://invalid.example/13812345678\"),-1234.50\n".encode()

    output, _stats = mask_csv(raw)

    rows = list(__import__("csv").reader(io.StringIO(output.decode("utf-8"))))
    assert rows[1][0] == "ZJ-001"
    assert rows[1][1].startswith("'")
    assert not rows[1][1].startswith("=")
    assert "13812345678" not in rows[1][1]
    assert rows[1][2] == "-1234.50"


def test_docx_masks_hyperlinks_nested_tables_and_all_package_text_parts():
    from docx.oxml.ns import qn

    document = Document()
    paragraph = document.add_paragraph("普通段落")
    hyperlink = paragraph._p.makeelement(qn("w:hyperlink"), {})
    run = paragraph._p.makeelement(qn("w:r"), {})
    text = paragraph._p.makeelement(qn("w:t"), {})
    text.text = "链接13812345678"
    run.append(text)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)
    outer = document.add_table(rows=1, cols=1)
    nested = outer.cell(0, 0).add_table(rows=1, cols=1)
    nested.cell(0, 0).text = "嵌套邮箱 nested@example.com"

    comments_part = document.part.package.next_partname("/word/comments%d.xml")
    from docx.opc.constants import CONTENT_TYPE as CT
    from docx.opc.packuri import PackURI
    from docx.opc.part import Part

    comments_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:comment w:id="1" w:author="QQ13812345678">'
        '<w:p><w:r><w:t>批注秘密 alpha@example.com</w:t></w:r></w:p>'
        '</w:comment></w:comments>'
    ).encode()
    document.part.package.parts.append(Part(
        PackURI(str(comments_part)), CT.WML_COMMENTS, comments_xml, document.part.package,
    ))
    buffer = io.BytesIO()
    document.save(buffer)
    augmented = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(buffer.getvalue())) as source_zip:
        with zipfile.ZipFile(augmented, "w") as target_zip:
            for item in source_zip.infolist():
                target_zip.writestr(item, source_zip.read(item))
            target_zip.writestr(
                "word/diagrams/data1.xml",
                '<dsp:dataModel xmlns:dsp="http://schemas.microsoft.com/office/drawing/2008/diagram">'
                '<dsp:pt><dsp:t>图形号码 13912345678</dsp:t></dsp:pt></dsp:dataModel>',
            )
            if "customXml/item1.xml" not in source_zip.namelist():
                target_zip.writestr(
                    "customXml/item1.xml",
                    '<root xmlns="urn:synthetic"><record>custom@example.com</record></root>',
                )
            target_zip.writestr(
                "docProps/custom.xml",
                '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties">'
                '<property name="Secret"><vt:lpwstr xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
                "属性13712345678</vt:lpwstr></property></Properties>",
            )

    output, _stats = mask_docx(augmented.getvalue(), ["项目代号甲"])

    with zipfile.ZipFile(io.BytesIO(output)) as package:
        xml_parts = [
            name for name in package.namelist()
            if name.endswith((".xml", ".rels"))
        ]
        combined = "\n".join(
            package.read(name).decode("utf-8", errors="replace") for name in xml_parts
        )
    for secret in (
        "13812345678", "nested@example.com", "alpha@example.com",
        "13912345678", "custom@example.com", "13712345678",
    ):
        assert secret not in combined
    assert "链接" in combined


def test_invalid_utf8_and_corrupt_docx_fail_closed():
    try:
        mask_csv(b"\xff\xfe\x00bad", extra_terms=[])
    except MaskingConversionError:
        pass
    else:
        raise AssertionError("非 UTF-8 CSV 必须失败，不能替换成乱码后继续导出")

    try:
        mask_docx(b"not a docx", extra_terms=[])
    except MaskingConversionError:
        pass
    else:
        raise AssertionError("损坏 DOCX 必须失败，不能生成看似成功的副本")
