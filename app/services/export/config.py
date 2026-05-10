from dataclasses import dataclass, field


@dataclass
class ExportConfig:
    pdf_backend: str = "weasyprint"
    template_dir: str = "app/services/export/templates"
    default_style: str = "default"
    enable_watermark: bool = False
    watermark_text: str = ""
    max_table_rows: int = 1000