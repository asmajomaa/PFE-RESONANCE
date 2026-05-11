import os

path = r"c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\resoencoder\core\graph.py"
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Standardize internal edge keys from "weight" to "strength"
content = content.replace('"weight": resonance', '"strength": resonance')
content = content.replace('key=lambda x: x["weight"]', 'key=lambda x: x["strength"]')
content = content.replace('edge["weight"]', 'edge["strength"]')

# 2. Update get_node_connections to return full dicts instead of just IDs
old_get_connections = """    def get_node_connections(self, node_id: int) -> List[int]:
        \"\"\"Alias for engine.py compatibility.\"\"\"
        with self._lock:
            if node_id >= len(self.edges): return []
            return [e["target"] for e in self.edges.get(node_id, [])]"""

new_get_connections = """    def get_node_connections(self, node_id: int) -> List[Dict[str, Any]]:
        \"\"\"Alias for engine.py compatibility. Returns full edge data.\"\"\"
        with self._lock:
            if node_id >= len(self.edges): return []
            return self.edges.get(node_id, [])"""

content = content.replace(old_get_connections, new_get_connections)

with open(path, 'w', encoding='utf-8') as f:
    f.write(content)

print("Standardized ResonanceGraph terminology and connection returns")
