"""R158: 知识图谱导出与可视化。

支持:
  - JSON 导出
  - GraphML 导出
  - HTML 可视化(力导向图)
  - DOT (Graphviz) 导出
"""
from __future__ import annotations

import html
import json
import time
from collections import Counter
from pathlib import Path

from app.core.knowledge_graph import (
    EntityType,
    KnowledgeGraph,
)

# 节点颜色(按类型)
_TYPE_COLORS: dict[EntityType, str] = {
    EntityType.REGULATION: "#FF6B6B",
    EntityType.CASE: "#4ECDC4",
    EntityType.METHOD: "#45B7D1",
    EntityType.PROJECT: "#FFA07A",
    EntityType.ISSUE: "#F7DC6F",
    EntityType.RISK: "#FF8C94",
    EntityType.CONTROL: "#95E1D3",
    EntityType.TERM: "#C9C9C9",
    EntityType.ORGANIZATION: "#BB8FCE",
    EntityType.PERSON: "#85C1E2",
    EntityType.SUBJECT: "#2ECC71",
    EntityType.BEHAVIOR: "#E67E22",
}


def export_json(graph: KnowledgeGraph) -> str:
    """导出为 JSON。"""
    data = {
        "stats": graph.stats(),
        "entities": [
            {
                "id": e.id, "name": e.name, "type": e.type.value,
                "description": e.description,
                "aliases": list(e.aliases),
                "source": e.source,
            }
            for e in graph._entities.values()
        ],
        "relations": [
            {
                "src": r.src, "dst": r.dst, "type": r.type.value,
                "weight": r.weight, "evidence": r.evidence,
            }
            for r in graph._relations
        ],
    }
    return json.dumps(data, ensure_ascii=False, indent=2)


def export_graphml(graph: KnowledgeGraph) -> str:
    """导出为 GraphML 格式。"""
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<graphml xmlns="http://graphml.graphdrawing.org/xmlns">',
        '  <key id="type" for="node" attr.name="type" attr.type="string"/>',
        '  <key id="name" for="node" attr.name="name" attr.type="string"/>',
        '  <key id="rel" for="edge" attr.name="rel" attr.type="string"/>',
        '  <key id="weight" for="edge" attr.name="weight" attr.type="double"/>',
        '  <graph id="audit-graph" edgedefault="directed">',
    ]
    for e in graph._entities.values():
        lines.append(
            f'    <node id="{html.escape(e.id)}">'
            f'<data key="name">{html.escape(e.name)}</data>'
            f'<data key="type">{e.type.value}</data>'
            f'</node>'
        )
    for r in graph._relations:
        lines.append(
            f'    <edge source="{html.escape(r.src)}" target="{html.escape(r.dst)}">'
            f'<data key="rel">{r.type.value}</data>'
            f'<data key="weight">{r.weight}</data>'
            f'</edge>'
        )
    lines.append('  </graph>')
    lines.append('</graphml>')
    return "\n".join(lines)


def export_dot(graph: KnowledgeGraph) -> str:
    """导出为 Graphviz DOT 格式。"""
    lines = [
        "digraph audit_graph {",
        "  rankdir=LR;",
        '  node [shape=box, style="rounded,filled", fontname="Microsoft YaHei"];',
    ]
    # 类型簇
    for etype in EntityType:
        members = graph.entities_by_type(etype)
        if not members:
            continue
        color = _TYPE_COLORS.get(etype, "#DDDDDD")
        lines.append(f'  subgraph cluster_{etype.value} {{')
        lines.append(f'    label="{etype.value}";')
        lines.append(f'    color="{color}";')
        lines.append('    style=filled;')
        lines.append(f'    fillcolor="{color}22";')
        for e in members:
            safe = e.id.replace("-", "_")
            lines.append(
                f'    "{safe}" [label="{html.escape(e.name)}", fillcolor="{color}"];'
            )
        lines.append("  }")
    # 边
    for r in graph._relations[:500]:  # 限制规模
        src = r.src.replace("-", "_")
        dst = r.dst.replace("-", "_")
        lines.append(f'  "{src}" -> "{dst}" [label="{r.type.value}"];')
    lines.append("}")
    return "\n".join(lines)


def export_html(graph: KnowledgeGraph, *, max_nodes: int = 200) -> str:
    """导出为 HTML 可视化(力导向图,使用 D3.js CDN)。"""
    # 限制规模
    if graph.entity_count > max_nodes:
        # 优先保留高频节点
        degree: Counter[str] = Counter()
        for r in graph._relations:
            degree[r.src] += 1
            degree[r.dst] += 1
        top_ids = {nid for nid, _ in degree.most_common(max_nodes)}
        entities = [e for e in graph._entities.values() if e.id in top_ids]
        entity_ids = {e.id for e in entities}
        relations = [r for r in graph._relations if r.src in entity_ids and r.dst in entity_ids]
    else:
        entities = list(graph._entities.values())
        relations = list(graph._relations)

    nodes_data = [
        {
            "id": e.id, "name": e.name, "type": e.type.value,
            "color": _TYPE_COLORS.get(e.type, "#999999"),
        }
        for e in entities
    ]
    links_data = [
        {
            "source": r.src, "target": r.dst,
            "type": r.type.value, "weight": r.weight,
        }
        for r in relations
    ]
    payload = json.dumps(
        {"nodes": nodes_data, "links": links_data},
        ensure_ascii=False,
    )
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>审计知识图谱 - 可视化</title>
<style>
  body {{ margin: 0; font-family: 'Microsoft YaHei', sans-serif; background: #f5f5f5; }}
  #header {{ padding: 10px 20px; background: #2c3e50; color: #fff; }}
  #header h1 {{ margin: 0; font-size: 18px; }}
  #stats {{ font-size: 12px; opacity: 0.8; margin-top: 4px; }}
  #graph {{ width: 100vw; height: calc(100vh - 60px); }}
  .legend {{ position: fixed; top: 70px; right: 20px; background: rgba(255,255,255,0.95);
            padding: 10px; border-radius: 4px; font-size: 12px; max-width: 200px; }}
  .legend-item {{ display: flex; align-items: center; margin: 2px 0; }}
  .legend-color {{ width: 14px; height: 14px; margin-right: 6px; border-radius: 2px; }}
</style>
</head>
<body>
<div id="header">
  <h1>审计知识图谱</h1>
  <div id="stats">实体: {len(nodes_data)} | 关系: {len(links_data)} | 生成时间: {time.strftime("%Y-%m-%d %H:%M:%S")}</div>
</div>
<div class="legend">
  <strong>实体类型</strong>
  {''.join(f'<div class="legend-item"><div class="legend-color" style="background:{c}"></div>{t.value}</div>' for t, c in _TYPE_COLORS.items())}
</div>
<div id="graph"></div>
<script src="https://d3js.org/d3.v7.min.js"></script>
<script>
const data = {payload};
const width = window.innerWidth;
const height = window.innerHeight - 60;
const svg = d3.select("#graph").append("svg")
  .attr("width", width).attr("height", height);
const g = svg.append("g");
const zoom = d3.zoom().scaleExtent([0.2, 8]).on("zoom", (e) => g.attr("transform", e.transform));
svg.call(zoom);
const sim = d3.forceSimulation(data.nodes)
  .force("link", d3.forceLink(data.links).id(d => d.id).distance(80))
  .force("charge", d3.forceManyBody().strength(-150))
  .force("center", d3.forceCenter(width / 2, height / 2));
const link = g.append("g").selectAll("line")
  .data(data.links).enter().append("line")
  .attr("stroke", "#999").attr("stroke-opacity", 0.5)
  .attr("stroke-width", d => Math.sqrt(d.weight || 1));
const node = g.append("g").selectAll("g")
  .data(data.nodes).enter().append("g")
  .call(d3.drag()
    .on("start", (e, d) => {{ if (!e.active) sim.alphaTarget(0.3).restart(); d.fx = d.x; d.fy = d.y; }})
    .on("drag", (e, d) => {{ d.fx = e.x; d.fy = e.y; }})
    .on("end", (e, d) => {{ if (!e.active) sim.alphaTarget(0); d.fx = null; d.fy = null; }})
  );
node.append("circle")
  .attr("r", 8).attr("fill", d => d.color).attr("stroke", "#fff").attr("stroke-width", 1.5);
node.append("text")
  .text(d => d.name).attr("font-size", 10).attr("dx", 10).attr("dy", 3);
node.append("title").text(d => d.name + " (" + d.type + ")");
sim.on("tick", () => {{
  link.attr("x1", d => d.source.x).attr("y1", d => d.source.y)
      .attr("x2", d => d.target.x).attr("y2", d => d.target.y);
  node.attr("transform", d => `translate(${{d.x}},${{d.y}})`);
}});
</script>
</body>
</html>"""


# ────────────── 便捷导出函数 ──────────────


def export_to_file(
    graph: KnowledgeGraph,
    out_dir: str | Path,
    *,
    formats: tuple[str, ...] = ("json", "html", "dot"),
) -> dict[str, Path]:
    """导出图谱到多个文件,返回路径映射。"""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    ts = time.strftime("%Y%m%d_%H%M%S")
    if "json" in formats:
        p = out / f"graph_{ts}.json"
        p.write_text(export_json(graph), encoding="utf-8")
        paths["json"] = p
    if "graphml" in formats:
        p = out / f"graph_{ts}.graphml"
        p.write_text(export_graphml(graph), encoding="utf-8")
        paths["graphml"] = p
    if "dot" in formats:
        p = out / f"graph_{ts}.dot"
        p.write_text(export_dot(graph), encoding="utf-8")
        paths["dot"] = p
    if "html" in formats:
        p = out / f"graph_{ts}.html"
        p.write_text(export_html(graph), encoding="utf-8")
        paths["html"] = p
    return paths
