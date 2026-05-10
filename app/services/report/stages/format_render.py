from jinja2 import Environment, BaseLoader
from app.services.report.pipeline import PipelineStage
from app.services.report.context import ReportContext


class FormatRenderStage(PipelineStage):
    @property
    def name(self) -> str:
        return "format_render"

    async def execute(self, ctx: ReportContext) -> ReportContext:
        template_str = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>{{ title }}</title>
<style>body{font-family:SimSun,serif;font-size:14px;line-height:1.8}
h1{text-align:center;font-size:22px}h2{font-size:16px}
table{border-collapse:collapse;width:100%}th,td{border:1px solid #333;padding:8px}
th{background:#4472C4;color:#fff}</style></head><body>
<h1>{{ title }}</h1>
{% if content %}<div>{{ content | replace('\n', '<br>') }}</div>{% endif %}
{% if findings %}
<h2>审计发现</h2>
<table><thead><tr><th>序号</th><th>问题描述</th><th>严重程度</th><th>相关法规</th><th>涉及金额</th></tr></thead><tbody>
{% for f in findings %}
<tr><td>{{ loop.index }}</td><td>{{ f.get('description','') }}</td>
<td>{{ f.get('severity','') }}</td><td>{{ f.get('regulation','') }}</td>
<td>{{ f.get('amount','') }}</td></tr>
{% endfor %}</tbody></table>{% endif %}
{% if regulations %}<h2>适用法规</h2><ul>
{% for r in regulations %}<li>{{ r }}</li>{% endfor %}</ul>{% endif %}
{% if evidence_items %}<h2>证据材料</h2><ul>
{% for e in evidence_items %}<li>{{ e }}</li>{% endfor %}</ul>{% endif %}
</body></html>"""
        env = Environment(loader=BaseLoader())
        template = env.from_string(template_str)
        ctx.rendered_html = template.render(
            title=ctx.title or "审计报告",
            content=ctx.generated_content or "",
            findings=ctx.findings,
            regulations=[r.get("regulation", str(r)) for r in ctx.regulations],
            evidence_items=[e.get("name", str(e)) for e in ctx.evidence_items],
        )
        return ctx