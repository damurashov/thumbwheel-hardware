#!/usr/bin/env python3

import argparse
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import cairosvg


SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)


def export_layer(board, output, layer, mirror):
    cmd = [
        "kicad-cli", "pcb", "export", "svg",
        "--layers", layer,
        "--page-size-mode", "2",
        "--black-and-white",
        "--output", str(output),
    ]

    if mirror:
        cmd.append("--mirror")

    cmd.append(str(board))

    subprocess.run(cmd, check=True)


def mm(value):
    """Convert SVG dimensions to millimeters."""
    value = value.strip()

    for unit, factor in [
        ("mm", 1.0),
        ("cm", 10.0),
        ("in", 25.4),
        ("pt", 25.4 / 72.0),
        ("px", 25.4 / 96.0),
    ]:
        if value.endswith(unit):
            return float(value[:-len(unit)]) * factor

    return float(value)


def read_svg(path):
    tree = ET.parse(path)
    root = tree.getroot()

    width = mm(root.attrib["width"])
    height = mm(root.attrib["height"])

    viewbox = root.attrib["viewBox"]

    return tree, width, height, viewbox


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("board", type=Path)
    parser.add_argument("-o", "--output", type=Path,
                        default=Path("foldout.pdf"))
    parser.add_argument("--gap", type=float, default=5.0,
                        help="Gap between panels in mm")
    parser.add_argument("--thickness", type=float, default=2.0,
                        help="copperclad thickness, in mm")

    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)

        front = Path("front.svg")
        back = Path("back.svg")

        # Front copper: mirrored
        export_layer(args.board, front, "F.Cu", True)

        # Back copper: normal
        export_layer(args.board, back, "B.Cu", False)

        front_tree, fw, fh, fv = read_svg(front)
        back_tree, bw, bh, bv = read_svg(back)

        if abs(fw - bw) > 0.01 or abs(fh - bh) > 0.01:
            raise RuntimeError("Front and back SVG dimensions differ")

        root = ET.Element(
            f"{{{SVG_NS}}}svg",
            {
                "width": f"{fw * 2 + args.gap}mm",
                "height": f"{fh}mm",
                "viewBox": f"0 0 {fw * 2 + args.gap} {fh}",
            }
        )

        def add_panel(tree, x, viewbox):
            group = ET.SubElement(
                root,
                f"{{{SVG_NS}}}g",
                {
                    "transform": f"translate({x}, 0)"
                }
            )

            for child in list(tree.getroot()):
                group.append(child)

        add_panel(front_tree, 0, fv)
        add_panel(back_tree, fw + args.gap, bv)

        # Fold line
        # Fold lines (accounting for FR-4 thickness)
        fold_x = fw + args.gap / 2

        for x in (fold_x - (args.thickness / 2), fold_x + (args.thickness / 2)):
            ET.SubElement(
                root,
                f"{{{SVG_NS}}}path",
                {
                    "d": f"M {x} 0 V {fh}",
                    "stroke": "black",
                    "stroke-width": "0.15",
                    "stroke-dasharray": "1,1",
                    "fill": "none",
                }
            )

        svg_data = ET.tostring(root, encoding="utf-8")

        args.output.parent.mkdir(parents=True, exist_ok=True)

        cairosvg.svg2pdf(
            bytestring=svg_data,
            write_to=str(args.output),
        )

        print(f"Generated: {args.output}")


if __name__ == "__main__":
    main()
