import zipfile
import re
from pathlib import Path
from jinja2 import Environment, meta

def extract_jinja_tags(file_path: str) -> list[str]:
    """
    Unzip the .docx at file_path, read word/document.xml,
    extract unique Jinja variables using Jinja2's AST parser.
    """
    path = Path(file_path)
    if not path.exists():
        return []

    try:
        with zipfile.ZipFile(file_path, 'r') as docx:
            if 'word/document.xml' not in docx.namelist():
                return []
            content = docx.read('word/document.xml').decode('utf-8')
    except (zipfile.BadZipFile, KeyError, Exception):
        return []

    # Strip XML tags to get raw text (handles docx splitting Jinja tags)
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(content)
        raw_text = "".join(root.itertext())
    except Exception:
        # Fallback regex if xml parsing fails
        raw_text = re.sub(r'<[^>]+>', '', content)
        
    try:
        env = Environment()
        ast = env.parse(raw_text)
        variables = meta.find_undeclared_variables(ast)
        # Convert the set of variables to a sorted list for consistent output
        return sorted(list(variables))
    except Exception:
        return []
