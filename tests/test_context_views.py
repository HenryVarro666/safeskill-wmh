import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

try:
    import nibabel as nib
    import numpy as np
    from PIL import Image
except ModuleNotFoundError as e:
    if e.name not in ("nibabel", "numpy", "PIL"):
        raise
    raise unittest.SkipTest("Optional MRI dependencies unavailable") from e

from harness.context_views import render
from harness.data import build

PANEL = 384


def write_flair(root, shape, affine):
    grids = np.indices(shape, dtype=np.float32)
    voxels = 1 + grids[0] * 0.25 + grids[1] * 0.5 + grids[2] * 12
    volume = nib.Nifti1Image(voxels, affine)
    volume.header.set_xyzt_units("mm")
    path = root / "flair.nii.gz"
    nib.save(volume, path)
    return path


def panel_bytes(image, row, col):
    x, y = col * PANEL, row * PANEL
    return image.crop((x, y, x + PANEL, y + PANEL)).tobytes()


class ContextViewTests(unittest.TestCase):
    def test_center_and_context_match_frozen_renderer_including_padding(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            path = write_flair(root, (20, 28, 9), np.diag([0.8, 1.2, 3, 1]))
            voxels = nib.load(path).get_fdata(dtype=np.float32)
            meta = {
                "subject": "synthetic",
                "window_positive_p005_p997": np.percentile(
                    voxels, (0.5, 99.7)
                ).tolist(),
                "label1_counts": list(range(1, 10)),
                "pixel_mm2": 0.96,
            }
            with Image.open(BytesIO(render(path, 3, 6))) as image:
                self.assertEqual(image.size, (768, 1152))
                self.assertEqual(image.mode, "RGB")
                self.assertFalse(image.info)
                for row, pair in enumerate(((3, 6), (2, 5), (4, 7))):
                    saved = next(build(root, f"synthetic_{row}", meta, path, pair))
                    with Image.open(root / saved["image"]) as reference:
                        self.assertEqual(
                            image.crop(
                                (0, row * PANEL, 2 * PANEL, (row + 1) * PANEL)
                            ).tobytes(),
                            reference.tobytes(),
                        )

    def test_swapping_centers_swaps_columns_at_every_level(self):
        with TemporaryDirectory() as scratch:
            path = write_flair(Path(scratch), (12, 16, 7), np.eye(4))
            with (
                Image.open(BytesIO(render(path, 2, 4))) as ab,
                Image.open(BytesIO(render(path, 4, 2))) as ba,
            ):
                for row in range(3):
                    for col in range(2):
                        self.assertEqual(
                            panel_bytes(ab, row, col), panel_bytes(ba, row, 1 - col)
                        )

    def test_udes_inferior_context_is_masked_without_changing_window(self):
        with TemporaryDirectory() as scratch:
            path = write_flair(Path(scratch), (240, 240, 48), np.diag([1, 1, 3, 1]))
            with (
                Image.open(BytesIO(render(path, 10, 18, udes=True))) as masked,
                Image.open(BytesIO(render(path, 10, 18))) as unmasked,
            ):
                for row in range(3):
                    for col in range(2):
                        if (row, col) != (1, 0):
                            self.assertEqual(
                                panel_bytes(masked, row, col),
                                panel_bytes(unmasked, row, col),
                            )
                self.assertIsNone(masked.crop((0, PANEL, PANEL, PANEL + 126)).getbbox())
                self.assertNotEqual(
                    panel_bytes(masked, 1, 0), panel_bytes(unmasked, 1, 0)
                )

    def test_rejects_missing_neighbors_and_duplicate_centers(self):
        with TemporaryDirectory() as scratch:
            path = write_flair(Path(scratch), (12, 16, 6), np.eye(4))
            for left, right in ((0, 2), (2, 5), (2, 2)):
                with (
                    self.subTest(left=left, right=right),
                    self.assertRaises(ValueError),
                ):
                    render(path, left, right)
