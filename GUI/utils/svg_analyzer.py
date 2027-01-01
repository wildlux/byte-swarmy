from pathlib import Path
import re


def analyze_svg(svg_path: Path) -> dict:
    """Analyze SVG file and return structural data."""
    content = svg_path.read_text(encoding="utf-8")
    colors = set(re.findall(r"#([0-9a-fA-F]{6})", content))
    vb = re.search(r'viewBox="([^"]+)"', content)
    width = re.search(r'width="(\d+)"', content)
    height = re.search(r'height="(\d+)"', content)
    font = re.search(r'font-family="([^"]+)"', content)
    return {
        "viewbox": vb.group(1) if vb else "",
        "dimensions": (
            int(width.group(1)) if width else 0,
            int(height.group(1)) if height else 0,
        ),
        "font": font.group(1) if font else "",
        "color_count": len(colors),
        "elements": {
            "rect": len(re.findall(r"<rect\b", content)),
            "path": len(re.findall(r"<path\b", content)),
            "text": len(re.findall(r"<text\b", content)),
            "circle": len(re.findall(r"<circle\b", content)),
        },
        "palette": sorted(colors, key=lambda x: int(x, 16)),
    }
