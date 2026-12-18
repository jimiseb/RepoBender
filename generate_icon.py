"""Build the Windows icon from Images/RepoBender_logo.png."""

import io
import os
import struct
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile


def generate_icon(source, destination):
    from PIL import Image, ImageOps

    sizes = (16, 20, 24, 32, 40, 48, 64, 128, 256)
    with Image.open(source) as logo:
        rgba = logo.convert("RGBA")
    frames = [ImageOps.pad(rgba, (size, size), Image.Resampling.LANCZOS, color=(0, 0, 0, 0))
              for size in sizes]
    buffer = io.BytesIO()
    frames[-1].save(buffer, format="ICO", sizes=[frame.size for frame in frames], append_images=frames[:-1])
    data = buffer.getvalue()

    # Some viewers preview the first directory entry, regardless of the other sizes.
    count = struct.unpack_from("<H", data, 4)[0]
    end = 6 + count * 16
    entries = [data[offset:offset + 16] for offset in range(6, end, 16)]
    entries.sort(key=lambda entry: entry[0] or 256, reverse=True)

    temp_path = None
    try:
        with NamedTemporaryFile(dir=destination.parent, suffix=".tmp", delete=False) as output:
            temp_path = Path(output.name)
            output.write(data[:6] + b"".join(entries) + data[end:])
        os.replace(temp_path, destination)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


if __name__ == "__main__":
    images = Path(__file__).resolve().parent / "Images"
    try:
        generate_icon(images / "RepoBender_logo.png", images / "RepoBender.ico")
    except ImportError:
        sys.exit("Icon generation requires Pillow. Install it with: python -m pip install Pillow")
    except (OSError, ValueError) as exc:
        sys.exit(f"Could not generate RepoBender.ico: {exc}")
    print("Generated Images/RepoBender.ico")
