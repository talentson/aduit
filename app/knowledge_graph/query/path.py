from collections import deque
from typing import Dict, List, Any
from app.knowledge_graph.models import KnowledgeGraph


class PathFinder:
    def __init__(self, graph: KnowledgeGraph):
        self.graph = graph

    def find(self, source_id: str, target_id: str, max_depth: int = 3) -> List[List[Dict[str, Any]]]:
        if source_id not in self.graph.entities or target_id not in self.graph.entities:
            return []
        paths = []
        queue = deque([(source_id, [source_id])])
        visited = {source_id}
        while queue:
            current, path = queue.popleft()
            if len(path) > max_depth + 1:
                continue
            if current == target_id:
                path_nodes = [{"id": nid, "name": self.graph.entities[nid].name,
                               "type": self.graph.entities[nid].entity_type.value}
                              for nid in path if nid in self.graph.entities]
                paths.append(path_nodes)
                continue
            for r in self.graph.relations.values():
                neighbor = None
                if r.source_id == current and r.target_id not in visited:
                    neighbor = r.target_id
                elif r.target_id == current and r.source_id not in visited:
                    neighbor = r.source_id
                if neighbor and neighbor in self.graph.entities:
                    visited.add(neighbor)
                    queue.append((neighbor, path + [neighbor]))
        return paths