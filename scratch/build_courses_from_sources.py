import os
import json
import re
from pathlib import Path

def clean_latex(text: str) -> str:
    # Strip comments
    text = re.sub(r'(?<!\\)%.*$', '', text, flags=re.MULTILINE)
    # Basic LaTeX replacements
    text = re.sub(r'\\textit\{([^}]+)\}', r'\1', text)
    text = re.sub(r'\\textbf\{([^}]+)\}', r'\1', text)
    text = re.sub(r'\\code\{([^}]+)\}', r'`\1`', text)
    text = re.sub(r'\\emph\{([^}]+)\}', r'\1', text)
    text = re.sub(r'\\label\{[^}]+\}', '', text)
    text = re.sub(r'\\index\{[^}]+\}', '', text)
    text = re.sub(r'\\%,', '%', text)
    text = re.sub(r'\\%', '%', text)
    text = re.sub(r'\\_', '_', text)
    text = re.sub(r'\\&', '&', text)
    
    # Inline math $...$ -> ...
    text = re.sub(r'\$([^$]+)\$', r'\1', text)
    
    # Section markers
    text = re.sub(r'\\section\{([^}]+)\}', r'\n\n## \1\n', text)
    text = re.sub(r'\\subsection\{([^}]+)\}', r'\n\n### \1\n', text)
    text = re.sub(r'\\subsubsection\{([^}]+)\}', r'\n\n#### \1\n', text)
    
    # Environments (like quote, itemize, enumerate, equation)
    text = re.sub(r'\\begin\{itemize\}', '', text)
    text = re.sub(r'\\end\{itemize\}', '', text)
    text = re.sub(r'\\begin\{enumerate\}', '', text)
    text = re.sub(r'\\end\{enumerate\}', '', text)
    text = re.sub(r'\\item\s+', '* ', text)
    
    # Clean up double backslashes and LaTeX equations
    text = re.sub(r'\\\\', '\n', text)
    text = re.sub(r'\\begin\{equation\}(.*?)\\end\{equation\}', r'\n\1\n', text, flags=re.DOTALL)
    text = re.sub(r'\\begin\{equation\*\}(.*?)\\end\{equation\*\}', r'\n\1\n', text, flags=re.DOTALL)
    
    # Remove remaining LaTeX commands
    text = re.sub(r'\\[a-zA-Z]+(\[[^\]]*\])?(\{[^}]*\})?', '', text)
    
    # Normalize whitespace
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()

def parse_thinkstats_latex():
    tex_path = Path("tmp_thinkstats/book/book.tex")
    if not tex_path.exists():
        print(f"Error: {tex_path} not found.")
        return
        
    print(f"Parsing {tex_path}...")
    content = tex_path.read_text(encoding="utf-8")
    
    # Find chapters
    # \chapter{Chapter Name}
    chapters = re.split(r'\\chapter\{([^}]+)\}', content)
    
    # The first element is before Chapter 1, skip it
    header = chapters[0]
    chapters = chapters[1:]
    
    output_dir = Path("data/prob_stats_course")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    chapter_num = 1
    for i in range(0, len(chapters), 2):
        if i + 1 >= len(chapters):
            break
        title = chapters[i].strip()
        body = chapters[i+1]
        
        # Stop if we hit the appendix or references
        if "Index" in title or "Bibliography" in title:
            break
            
        clean_body = clean_latex(body)
        full_content = f"Chapter {chapter_num}: {title}\n\n{clean_body}"
        
        # Sanitize title part only
        safe_title = re.sub(r'[\\/*?:"<>|]', '', title.lower().replace(' ', '_').replace(',', ''))
        filename = output_dir / f"ch{chapter_num:02d}_{safe_title}.txt"
        
        # Clean up any misplaced files in root from previous run
        misplaced = Path(f"dataprob_stats_coursech{chapter_num:02d}_{safe_title}.txt")
        if misplaced.exists():
            misplaced.unlink()
            
        filename.write_text(full_content, encoding="utf-8")
        print(f"Created {filename}")
        chapter_num += 1

def parse_notebook(nb_path: Path) -> str:
    try:
        with open(nb_path, "r", encoding="utf-8") as f:
            nb = json.load(f)
    except Exception as e:
        print(f"Error reading {nb_path}: {e}")
        return ""
        
    lines = []
    for cell in nb.get("cells", []):
        cell_type = cell.get("cell_type")
        source = cell.get("source", [])
        if isinstance(source, str):
            source = [source]
            
        cell_text = "".join(source).strip()
        if not cell_text:
            continue
            
        if cell_type == "markdown":
            lines.append(cell_text)
        elif cell_type == "code":
            lines.append(f"```python\n{cell_text}\n```")
            
    return "\n\n".join(lines)

def build_python_ds_and_ml():
    pdsh_dir = Path("tmp_pdsh/notebooks")
    if not pdsh_dir.exists():
        print(f"Error: {pdsh_dir} not found.")
        return
        
    # Python for Data Science Target
    py_ds_dir = Path("data/python_ds_course")
    py_ds_dir.mkdir(parents=True, exist_ok=True)
    
    # Machine Learning Target
    ml_dir = Path("data/ml_course")
    ml_dir.mkdir(parents=True, exist_ok=True)
    
    # Group notebooks by course / chapter
    numpy_files = sorted(list(pdsh_dir.glob("02.*.ipynb")))
    pandas_files = sorted(list(pdsh_dir.glob("03.*.ipynb")))
    viz_files = sorted(list(pdsh_dir.glob("04.*.ipynb")))
    
    ml_intro_files = sorted(list(pdsh_dir.glob("05.01*.ipynb"))) + sorted(list(pdsh_dir.glob("05.02*.ipynb")))
    ml_supervised_files = sorted(list(pdsh_dir.glob("05.06*.ipynb"))) + sorted(list(pdsh_dir.glob("05.07*.ipynb")))
    ml_unsupervised_files = sorted(list(pdsh_dir.glob("05.09*.ipynb"))) + sorted(list(pdsh_dir.glob("05.11*.ipynb")))
    ml_feature_files = sorted(list(pdsh_dir.glob("05.03*.ipynb"))) + sorted(list(pdsh_dir.glob("05.04*.ipynb")))

    # 1. NumPy Chapter
    print("Building Python for Data Science chapters...")
    numpy_content = "\n\n".join([parse_notebook(f) for f in numpy_files])
    (py_ds_dir / "ch01_numpy_and_vectorized_computation.txt").write_text(
        f"Chapter 1: NumPy and Vectorized Computation\n\n{numpy_content}", encoding="utf-8"
    )
    print("Created ch01_numpy_and_vectorized_computation.txt")

    # 2. Pandas Chapter
    pandas_content = "\n\n".join([parse_notebook(f) for f in pandas_files])
    (py_ds_dir / "ch02_pandas_and_data_manipulation.txt").write_text(
        f"Chapter 2: Pandas and Data Manipulation\n\n{pandas_content}", encoding="utf-8"
    )
    print("Created ch02_pandas_and_data_manipulation.txt")

    # 3. Visualization Chapter
    viz_content = "\n\n".join([parse_notebook(f) for f in viz_files])
    (py_ds_dir / "ch03_data_visualization_and_analysis.txt").write_text(
        f"Chapter 3: Data Visualization and Analysis\n\n{viz_content}", encoding="utf-8"
    )
    print("Created ch03_data_visualization_and_analysis.txt")

    # 4. ML Overwrites / Suppliments
    print("Building Machine Learning chapters...")
    ml_supervised_content = "\n\n".join([parse_notebook(f) for f in ml_supervised_files])
    (ml_dir / "ch02_supervised_learning.txt").write_text(
        f"Chapter 2: Supervised Learning\n\n{ml_supervised_content}", encoding="utf-8"
    )
    print("Overwrote ch02_supervised_learning.txt with textbook content")

    ml_unsupervised_content = "\n\n".join([parse_notebook(f) for f in ml_unsupervised_files])
    (ml_dir / "ch03_unsupervised_learning.txt").write_text(
        f"Chapter 3: Unsupervised Learning\n\n{ml_unsupervised_content}", encoding="utf-8"
    )
    print("Overwrote ch03_unsupervised_learning.txt with textbook content")

    ml_feature_content = "\n\n".join([parse_notebook(f) for f in ml_feature_files])
    (ml_dir / "ch04_feature_engineering_and_validation.txt").write_text(
        f"Chapter 4: Feature Engineering and Validation\n\n{ml_feature_content}", encoding="utf-8"
    )
    print("Created ch04_feature_engineering_and_validation.txt")

if __name__ == "__main__":
    parse_thinkstats_latex()
    build_python_ds_and_ml()
