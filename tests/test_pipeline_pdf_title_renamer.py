"""单元测试：17_PDF_Title_Renamer 标题提取与重命名规范。"""

from __future__ import annotations

from pathlib import Path
import pytest

from scripts.pipeline.literature.pdf_title_renamer import PDFSanitizer


def test_smart_title_case_scientific_tokens() -> None:
    """测试科学缩写与大小写格式化。"""
    raw = "optimal approaches for cpg and mrna vaccines in phase IIa trials"
    simplified = PDFSanitizer()._simplify_filename(raw)
    assert "Optimal_Approaches_for_CpG_and_mRNA_Vaccines_in_Phase_IIa_Trials" in simplified


def test_smart_colon_and_clinical_phase() -> None:
    """测试冒号处理：副标题包含 clinical/phase 时保留，否则截断。"""
    # 包含 phase/trial 保留
    title_with_phase = "A Novel Adjuvant: A Phase I/IIa Randomized Trial"
    simplified1 = PDFSanitizer()._simplify_filename(title_with_phase)
    assert "Phase_I_IIa" in simplified1
    assert "Randomized_Trial" in simplified1

    # 普通副标题截断
    title_normal = "Vaccine Development: An Overview of the Last Century"
    simplified2 = PDFSanitizer()._simplify_filename(title_normal)
    assert simplified2 == "Vaccine_Development"

    # 中文冒号硬截断
    title_cn = "重组新型冠状病毒疫苗：临床安全性评估与观察"
    simplified_cn = PDFSanitizer()._simplify_filename(title_cn)
    assert simplified_cn == "重组新型冠状病毒疫苗"


def test_smart_bracket_removal() -> None:
    """测试括号处理：保留专业术语内容，删除无意义纯符号。"""
    raw = "Expression of Antigen in (Pichia pastoris) System [10.1016/j.vaccine]"
    simplified = PDFSanitizer()._simplify_filename(raw)
    assert "Pichia_Pastoris" in simplified
    assert "[" not in simplified
    assert "]" not in simplified


def test_masthead_and_publisher_noise_filtering() -> None:
    """测试期刊名、待刊横幅、出版商元数据黑名单过滤。"""
    assert PDFSanitizer._is_journal_masthead_only("Vaccine")
    assert PDFSanitizer._is_journal_masthead_only("Nature Communications")
    assert PDFSanitizer._is_journal_masthead_only("PLOS ONE")
    assert PDFSanitizer._is_journal_masthead_only("Vaccines")
    assert PDFSanitizer._is_journal_masthead_only("Cells")

    # 普通正文标题不可被误判为 masthead
    assert not PDFSanitizer._is_journal_masthead_only("Optimal approaches to data collection")
    assert not PDFSanitizer._is_journal_masthead_only("Safety and immunogenicity of novel adjuvants")

    # 待刊横幅与出版商角色
    assert PDFSanitizer._is_publisher_status_line("ARTICLE IN PRESS")
    assert PDFSanitizer._is_publisher_status_line("Accepted Manuscript")
    assert PDFSanitizer._is_publisher_metadata_only("Academic Editor")
    assert PDFSanitizer._is_publisher_metadata_only("Author Contributions")


def test_volume_and_boilerplate_filtering() -> None:
    """测试卷期页码与出版商链接过滤。"""
    assert PDFSanitizer._is_volume_header_line("Vaccine 31 (2013) 1870–1876")
    assert PDFSanitizer._is_volume_header_line("31 (2013) 1870– 1876")
    assert PDFSanitizer._is_boilerplate_line("Contents lists available at SciVerse ScienceDirect")
    assert PDFSanitizer._is_boilerplate_line("journal homepage: www.elsevier.com/locate/vaccine")
    assert PDFSanitizer._is_boilerplate_line("j ourna l ho me pag e: www.elsevier.com/locate/vaccine")
    assert PDFSanitizer._is_boilerplate_line("a r t i c l e i n f o")


def test_target_pdf_extraction_mock(tmp_path: Path) -> None:
    """使用动态构建的 PDF 文档测试端到端标题提取与年份验证。"""
    try:
        import fitz
    except ImportError:
        pytest.skip("PyMuPDF (fitz) is not installed")

    doc = fitz.open()
    doc.set_metadata(
        {
            "title": (
                "Optimal approaches to data collection and analysis of potential "
                "immune mediated disorders in clinical trials of new vaccines"
            ),
            "creationDate": "D:20130214015733Z",
        }
    )
    page = doc.new_page()
    page.insert_text((50, 50), "Vaccine 31 (2013) 1870-1876", fontsize=6.4)
    page.insert_text((50, 100), "Contents lists available at SciVerse ScienceDirect", fontsize=8.0)
    page.insert_text(
        (50, 150),
        "Optimal approaches to data collection and analysis of potential "
        "immune mediated disorders in clinical trials of new vaccines",
        fontsize=13.5,
    )
    page.insert_text((50, 200), "Fernanda Tavares Da Silva, Filip De Keyser", fontsize=10.5)

    pdf_file = tmp_path / "sample.pdf"
    doc.save(pdf_file)
    doc.close()

    sanitizer = PDFSanitizer(output_dir=str(tmp_path / "out"))
    raw_title, year = sanitizer._scan_payload(pdf_file)

    assert "Optimal approaches to data collection and analysis" in raw_title
    assert "immune mediated disorders" in raw_title
    assert year == "2013"

    simplified = sanitizer._simplify_filename(raw_title)
    assert simplified.startswith("Optimal_Approaches_to_Data_Collection_and_Analysis_of_Potential_Immune")


def test_dedupe_filename(tmp_path: Path) -> None:
    """测试文件名防重名递增编号。"""
    sanitizer = PDFSanitizer(output_dir=str(tmp_path))
    (tmp_path / "Document_Name-2023.pdf").touch()
    name1 = sanitizer._dedupe_filename(tmp_path, "Document_Name-2023")
    assert name1 == "Document_Name-2023_1"
    (tmp_path / "Document_Name-2023_1.pdf").touch()
    name2 = sanitizer._dedupe_filename(tmp_path, "Document_Name-2023")
    assert name2 == "Document_Name-2023_2"


def test_extract_pmid_and_doi_priority() -> None:
    """测试 PMID / DOI 提取及 PMID 优先逻辑。"""
    text_with_both = (
        "Published online 2022. doi: 10.1016/j.vaccine.2022.01.045.\n"
        "PMID: 35123456\n"
    )
    pmid = PDFSanitizer._extract_pmid(text_with_both)
    doi = PDFSanitizer._extract_doi(text_with_both)
    assert pmid == "35123456"
    assert doi == "10.1016/j.vaccine.2022.01.045"
    assert PDFSanitizer._format_identifier_prefix(pmid=pmid, doi=doi) == "PMID35123456"

    # 仅 DOI 时，斜杠替换为下划线
    assert (
        PDFSanitizer._format_identifier_prefix(pmid="", doi=doi)
        == "DOI10.1016_j.vaccine.2022.01.045"
    )

    # 从 PubMed URL 与文件名提取
    assert PDFSanitizer._extract_pmid("https://pubmed.ncbi.nlm.nih.gov/29876543/") == "29876543"
    assert PDFSanitizer._extract_pmid("", filename="paper_PMID24681357_2020") == "24681357"

    # 从 doi.org URL 提取并去除尾部标点
    assert (
        PDFSanitizer._extract_doi("Available at https://doi.org/10.1038/s41586-023-06123-4),")
        == "10.1038/s41586-023-06123-4"
    )
    # 从文件名中还原下划线 DOI
    assert (
        PDFSanitizer._extract_doi("", filename="10.1016_j.vaccine.2013.01.045-2013")
        == "10.1016/j.vaccine.2013.01.045"
    )


def test_condense_research_summary_and_compose() -> None:
    """测试三段式精简研究基础信息提取与最终文件名拼装。"""
    sanitizer = PDFSanitizer(name_mode="compact")

    raw_title = (
        "Safety and immunogenicity of a novel mRNA COVID-19 vaccine in healthy adults: "
        "a phase I/IIa randomized double-blind trial"
    )
    summary = sanitizer._condense_research_summary(raw_title)
    assert "Phase_I_IIa" in summary
    assert "Safety" in summary
    assert "Immunogenicity" in summary
    assert "mRNA" in summary
    assert "COVID-19" in summary
    assert len(summary) <= sanitizer.compact_max_chars

    composed_pmid = sanitizer._compose_filename(raw_title, "2022", identifier="PMID35123456")
    assert composed_pmid.startswith("PMID35123456_")
    assert composed_pmid.endswith("-2022")

    composed_no_id = sanitizer._compose_filename(raw_title, "2022", identifier="")
    assert not composed_no_id.startswith("PMID")
    assert not composed_no_id.startswith("DOI")
    assert composed_no_id.endswith("-2022")

    # 中文标题精简
    cn_summary = sanitizer._condense_research_summary("重组新型冠状病毒疫苗：I/II期临床安全性与免疫原性评估")
    assert cn_summary == "重组新型冠状病毒疫苗"

    # full 模式保留原有行为
    full_sanitizer = PDFSanitizer(name_mode="full")
    full_name = full_sanitizer._compose_filename(raw_title, "2022", identifier="PMID35123456")
    assert not full_name.startswith("PMID35123456_")
    assert full_name.endswith("-2022")


def test_compact_end_to_end_pdf_metadata(tmp_path: Path) -> None:
    """端到端测试动态 PDF：提取 PMID/DOI + 分期 + 疫苗方向 + 年份并生成三段式文件名。"""
    try:
        import fitz
    except ImportError:
        pytest.skip("PyMuPDF (fitz) is not installed")

    doc = fitz.open()
    doc.set_metadata(
        {
            "title": "Safety and immunogenicity of CpG adjuvanted HBV vaccine: a Phase II trial",
            "creationDate": "D:20210610120000Z",
        }
    )
    page = doc.new_page()
    page.insert_text((50, 50), "Vaccine 39 (2021) 4512-4520", fontsize=7.0)
    page.insert_text((50, 80), "doi: 10.1016/j.vaccine.2021.06.012", fontsize=8.0)
    page.insert_text((50, 100), "PMID: 34123456", fontsize=8.0)
    page.insert_text(
        (50, 150),
        "Safety and immunogenicity of CpG adjuvanted HBV vaccine: a Phase II trial",
        fontsize=14.0,
    )

    pdf_file = tmp_path / "hbv_paper.pdf"
    doc.save(pdf_file)
    doc.close()

    sanitizer = PDFSanitizer(output_dir=str(tmp_path / "out"), name_mode="compact")
    meta = sanitizer._scan_metadata(pdf_file)
    assert meta["pmid"] == "34123456"
    assert meta["doi"] == "10.1016/j.vaccine.2021.06.012"
    assert meta["identifier"] == "PMID34123456"
    assert meta["year"] == "2021"

    final_name = sanitizer._compose_filename(
        meta["raw_title"],
        meta["year"],
        identifier=meta["identifier"],
        text_payload=meta["text_payload"],
    )
    assert final_name.startswith("PMID34123456_")
    assert "Phase_II" in final_name
    assert "Safety" in final_name
    assert "HBV" in final_name
    assert final_name.endswith("-2021")


def test_abbreviation_learning_preserves_multiple_indications() -> None:
    """回归测试：多适应症长标题通过首屏缩写学习保留全部关键终点。"""
    raw_title = (
        "Adjuvanted Recombinant Zoster Vaccine is Effective Against Herpes Zoster Ophthalmicus, "
        "and is Associated With Lower Risk of Acute Myocardial Infarction and Stroke in Adults Aged ≥ 50 Years"
    )
    abstract_text = (
        "Background. Herpes zoster (HZ) and HZ ophthalmicus (HZO) are associated with an increased risk "
        "of cardiovascular complications, such as acute myocardial infarction (AMI) and stroke. "
        "We evaluated recombinant zoster vaccine (RZV) and risk of HZO, hospitalized AMI, and stroke."
    )
    sanitizer = PDFSanitizer(name_mode="compact")
    abbrs = sanitizer._extract_defined_abbreviations(abstract_text)
    abbr_dict = dict(abbrs)
    assert abbr_dict.get("recombinant zoster vaccine") == "RZV"
    assert abbr_dict.get("herpes zoster ophthalmicus") == "HZO"
    assert abbr_dict.get("acute myocardial infarction") == "AMI"

    final_name = sanitizer._compose_filename(
        raw_title,
        "2025",
        identifier="DOI10.1093_cid_ciaf440",
        text_payload=abstract_text,
    )
    assert final_name == "DOI10.1093_cid_ciaf440_Adjuvanted_RZV_HZO_AMI_Stroke_Adults-2025"
