
import sys

file_path = r"c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\resoencoder\etl\llm_labeler.py"

with open(file_path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_lines = []
skip = False
for i, line in enumerate(lines):
    if "if p_name == \"synthetic\" and self.encoder:" in line:
        new_lines.append(line)
        new_lines.append("            try:\n")
        new_lines.append("                text_to_embed = course.get('text_prompt', course.get('text', ''))\n")
        new_lines.append("                signature = self.encoder.encode_single(text_to_embed)\n")
        new_lines.append("                if not signature:\n")
        new_lines.append("                    return None\n")
        new_lines.append("                emb_res = signature.to_dict()\n")
        new_lines.append("                dist = emb_res.get('concept_distribution', {})\n")
        new_lines.append("                difficulty = emb_res.get('difficulty', 5.0)\n")
        new_lines.append("                from resoencoder.schemas import LabelResult\n")
        new_lines.append("                res = LabelResult(\n")
        new_lines.append("                    fundamental=dist.get('fundamental', 0.2),\n")
        new_lines.append("                    procedural=dist.get('procedural', 0.2),\n")
        new_lines.append("                    analytical=dist.get('analytical', 0.2),\n")
        new_lines.append("                    applicative=dist.get('applicative', 0.2),\n")
        new_lines.append("                    creative=dist.get('creative', 0.2),\n")
        new_lines.append("                    difficulty=max(1.0, min(10.0, difficulty)),\n")
        new_lines.append("                    confidence=0.95,\n")
        new_lines.append("                    reasoning=\"Synthesized via Mathematical Encoder (Local).\",\n")
        new_lines.append("                    uncertainty_score=0.05,\n")
        new_lines.append("                    provider_metadata={\"model\": \"synthetic\"}\n")
        new_lines.append("                )\n")
        new_lines.append("                return {\n")
        new_lines.append("                    \"text\": text_to_embed,\n")
        new_lines.append("                    \"labels\": res.model_dump(),\n")
        new_lines.append("                    \"usage\": {\"input_tokens\": 0, \"output_tokens\": 0},\n")
        new_lines.append("                    \"model\": \"synthetic\"\n")
        new_lines.append("                }\n")
        new_lines.append("            except Exception as e:\n")
        new_lines.append("                self.logger.error(f\"Synthetic labeling failed: {e}\")\n")
        new_lines.append("                return None\n")
        skip = True
    elif skip and "provider = self.providers.get(p_name)" in line:
        new_lines.append("\n")
        new_lines.append(line)
        skip = False
    elif not skip:
        new_lines.append(line)

with open(file_path, 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print("File patched successfully with correct schema.")
