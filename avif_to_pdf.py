# /// script
# requires-python = ">=3.14"
# dependencies = [
#     "pillow>=12.2.0",
#     "pillow-avif-plugin>=1.5.5",
# ]
# ///

import sys
from pathlib import Path

import pillow_avif  # noqa: F401
from PIL import Image


def natural_sort_key(path: Path):
    """Return a numeric-aware sorting key for slide filenames."""
    import re

    parts = re.split(r"(\d+)", path.stem)
    return [int(p) if p.isdigit() else p.lower() for p in parts]


def main():
    """Convert the command-line input directory into one ordered PDF."""
    if len(sys.argv) != 3:
        print(
            "Usage: python avif_to_pdf.py <input-directory> <output.pdf>",
            file=sys.stderr,
        )
        sys.exit(1)

    input_dir = Path(sys.argv[1])
    output_pdf = Path(sys.argv[2])

    if not input_dir.is_dir():
        print(f"Directory does not exist: {input_dir}", file=sys.stderr)
        sys.exit(1)

    avif_files = sorted(
        input_dir.glob("*.avif"),
        key=natural_sort_key,
    )

    if not avif_files:
        print(f"No AVIF files found in {input_dir}", file=sys.stderr)
        sys.exit(1)

    pdf_pages = []

    for avif_file in avif_files:
        print(f"Adding {avif_file.name}")

        img = Image.open(avif_file)

        # PDFs require RGB/RGBA-compatible formats
        if img.mode in ("RGBA", "LA"):
            background = Image.new("RGB", img.size, (255, 255, 255))
            background.paste(
                img,
                mask=img.getchannel("A"),
            )
            img = background
        else:
            img = img.convert("RGB")

        pdf_pages.append(img)

    first_page = pdf_pages[0]
    remaining_pages = pdf_pages[1:]

    first_page.save(
        output_pdf,
        "PDF",
        resolution=300.0,
        save_all=True,
        append_images=remaining_pages,
    )

    print(f"Created: {output_pdf}")


if __name__ == "__main__":
    main()
