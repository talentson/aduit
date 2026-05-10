from app.services.export.base import StyleConfig, PageConfig


class StyleManager:
    def __init__(self, config=None):
        self._config = config or StyleConfig()

    @property
    def config(self) -> StyleConfig:
        return self._config

    def default_css(self) -> str:
        c = self._config
        return f"""
        body {{ font-family: {c.font_family}; font-size: {c.font_size}px; line-height: {c.line_height}; }}
        h1 {{ font-size: {c.title_size}px; text-align: center; }}
        h2 {{ font-size: {c.heading_size}px; }}
        .header {{ color: {c.primary_color}; }}
        table {{ border-collapse: collapse; width: 100%; margin: 10px 0; }}
        th, td {{ border: 1px solid #333; padding: 8px; text-align: left; }}
        th {{ background-color: #4472C4; color: white; }}
        """