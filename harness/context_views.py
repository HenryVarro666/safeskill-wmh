"""Render unlabeled axial context from FLAIR alone using the paired-view geometry."""

from hashlib import file_digest
from io import BytesIO
from operator import index

import nibabel as nib
import numpy as np
from PIL import Image

from .core import ROOT, check, digest, save, store
from .overlays import PANEL
from .udes_pairs import ANTERIOR_START_Y, ORBITAL_STOP_Z, SHAPE


# The adjacent slice at z=9 can retain orbital signal. Apply one rule to
# every UDES2 panel; all near centers are at z>=10.
CONTEXT_ORBITAL_STOP_Z = ORBITAL_STOP_Z + 1


def render(flair_path, left_z, right_z, udes=False) -> bytes:
    """Return a two-column PNG with center, inferior and superior rows.

    The input indices are zero-based canonical RAS slices. The FLAIR window
    is computed before applying the UDES2 display-only anterior mask.
    """
    volume = nib.as_closest_canonical(nib.load(flair_path))
    if (
        len(volume.shape) != 3
        or nib.aff2axcodes(volume.affine) != ("R", "A", "S")
        or volume.header.get_xyzt_units()[0] != "mm"
    ):
        raise ValueError("Expected a three-dimensional FLAIR volume in millimeters")
    if udes and volume.shape != SHAPE:
        raise ValueError("Unexpected native grid for UDES2 display masking")
    left, right = index(left_z), index(right_z)
    if left == right or any(not 1 <= z < volume.shape[2] - 1 for z in (left, right)):
        raise ValueError("Expected distinct center slices with both neighbors in bounds")

    voxels = volume.get_fdata(dtype=np.float32)
    positive = voxels[voxels > 0]
    if not positive.size or not np.isfinite(voxels).all():
        raise ValueError("Invalid FLAIR intensities")
    lo, hi = map(float, np.percentile(positive, (0.5, 99.7)))
    if not hi > lo:
        raise ValueError("Invalid FLAIR display window")
    if udes:
        voxels[:, ANTERIOR_START_Y:, :CONTEXT_ORBITAL_STOP_Z] = 0

    width, height = np.array(volume.shape[:2]) * nib.affines.voxel_sizes(volume.affine)[:2]
    scale = PANEL / max(width, height)
    size = round(width * scale), round(height * scale)
    offset = tuple((PANEL - length) // 2 for length in size)
    canvas = Image.new("RGB", (2 * PANEL, 3 * PANEL))
    panels = {}
    for row, delta in enumerate((0, -1, 1)):
        for col, center in enumerate((left, right)):
            z = center + delta
            if z not in panels:
                gray = np.clip((voxels[:, :, z].T[::-1] - lo) / (hi - lo), 0, 1)
                raster = Image.fromarray(np.rint(255 * gray).astype("uint8"))
                panels[z] = raster.resize(size, Image.Resampling.LANCZOS)
            canvas.paste(panels[z], (col * PANEL + offset[0], row * PANEL + offset[1]))
    buffer = BytesIO()
    canvas.save(buffer, format="PNG")
    return buffer.getvalue()

def make_inputs():
    """Freeze the reverse contexts for the near pairs in study 07 order."""
    from .rsi_run import EXTERNAL, OLD, source

    home = ROOT / "rsi08"
    records = []
    digests = set()
    for tag, root, choices in (
        ("challenge", OLD, source("dev") + source("validation")),
        ("udes", EXTERNAL, source("external")),
    ):
        for trial in sorted(choices, key=lambda r: r["subject"]):
            if trial["gap"] != "near":
                continue
            back = trial["back"]
            meta = back["meta"]
            flair_id = meta["flair_source"].rsplit("/", 1)[-1]
            volume = root / "raw" / f"{flair_id}.nii.gz"
            with volume.open("rb") as handle:
                check(file_digest(handle, "sha1").hexdigest() == meta["flair_sha1"], "Source FLAIR checksum")
            left, right = meta["left_z"], meta["right_z"]
            data = render(volume, left, right, udes=tag == "udes")
            original = root / back["image"]
            check(digest(original.read_bytes()) == back["sha"], "Frozen center image digest")
            with Image.open(BytesIO(data)) as context, Image.open(original) as center:
                check(
                    context.crop((0, 0, 2 * PANEL, PANEL)).tobytes() == center.tobytes(),
                    "Context center pixels differ from the frozen reverse view",
                )

            sha = digest(data)
            check(sha not in digests, "Repeated context image")
            digests.add(sha)
            path = f"images/{sha[:20]}.png"
            store(home / path, data)
            adjacent = {left - 1, left + 1, right - 1, right + 1}
            records.append(
                {
                    "source": tag,
                    "subject": trial["subject"],
                    "sha": sha,
                    "image": path,
                    "unique_extra": len(adjacent - {left, right}),
                }
            )
    check(len(records) == 220, "Expected 220 reverse context inputs")
    save(home / "inputs.json", records)
    print(f"Verified and saved {len(records)} reverse context inputs.")


if __name__ == "__main__":
    make_inputs()
