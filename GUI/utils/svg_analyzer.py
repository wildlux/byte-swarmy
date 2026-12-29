from pathlib import Path
import re


def analyze_svg(svg_path: Path) -> dict:
    """Analyze SVG file and return structural data."""
    content = svg_path.read_text(encoding="utf-8")
    
    colors = set(re.findall(r"#([0-9a-fA-F]{6})", content))
    
    return {
        "viewbox": re.search(r"viewBox\"\"([^\""]+)\"\"", content).group(1),
        "dimensions": (int(re.search(r"width\\\"(\d+)\\\"\", content).group(1)),
                       int(re.search(r"height\\\"(\\d+)\\\"\", content).group(1))),
        "font": re.search(r"font-family\\\"([^\\\"]+)\\\"\", content).group(1),
        "color_count": len(colors),
        "elements": {
            "rect": len(re.findall(r"<rect", content)),
            "path": len(re.findall(r"<path", content)),
            "text": len(re.findall(r"<text", content)),
            "circle": len(re.findall(r"<circle", content)),
        },
        "palette": sorted(colors, key=lambda x: int(x, 16))
    }
'''
with open('GUI/utils/svg_analyzer.py', 'w') as f:
    f.write(module_code)
print('Module creato')
PYEOF
