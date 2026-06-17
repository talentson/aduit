// 知识图谱可视化组件(基于 D3.js)
import React, { useEffect, useRef } from 'react';

interface Entity { id: string; name: string; type: string; }
interface Props { entities: Entity[]; relations: Array<{ src: string; dst: string; type: string }>; }

export const KnowledgeGraphView: React.FC<Props> = ({ entities, relations }) => {
  const ref = useRef<SVGSVGElement>(null);

  useEffect(() => {
    if (!ref.current) return;
    // D3 渲染(简化)
    const svg = ref.current;
    svg.innerHTML = '';
    entities.forEach((e, i) => {
      const angle = (i / entities.length) * Math.PI * 2;
      const r = 150;
      const cx = 200 + Math.cos(angle) * r;
      const cy = 200 + Math.sin(angle) * r;
      const c = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
      c.setAttribute('cx', String(cx));
      c.setAttribute('cy', String(cy));
      c.setAttribute('r', '8');
      c.setAttribute('fill', '#4ECDC4');
      svg.appendChild(c);
    });
  }, [entities, relations]);

  return <svg ref={ref} width={400} height={400} />;
};
