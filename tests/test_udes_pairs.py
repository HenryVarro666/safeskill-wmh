import hashlib
import tempfile
import unittest
from pathlib import Path

try:
    import nibabel as nib
    import numpy as np

    from harness.cue_pairs import far
    from harness.udes_pairs import (
        DOI,
        SHAPE,
        mask_inferior_anterior,
        render_rows,
        screen_case,
        verify_images,
        verify_label_preservation,
    )
except ModuleNotFoundError as e:
    if e.name not in ("nibabel", "numpy", "PIL"):
        raise
    raise unittest.SkipTest("Optional MRI dependencies unavailable") from e


class UdesPairsTests(unittest.TestCase):
    def fixture(self, root, *, label=1):
        raw = root / "raw"
        raw.mkdir()
        shape = SHAPE
        affine = np.diag([1, 1, 3, 1])
        flair = np.indices(shape).sum(axis=0).astype(np.float32)
        mask = np.zeros(shape, dtype=np.uint8)
        for z, count in enumerate((38, 40, 15, 0), start=25):
            mask[0, :count, z] = label
        pins = []
        for fid, voxels in enumerate((flair, mask), 1):
            img = nib.Nifti1Image(voxels, affine)
            img.header.set_xyzt_units("mm")
            path = raw / f"{fid}.nii.gz"
            nib.save(img, path)
            pins.extend((fid, hashlib.sha1(path.read_bytes()).hexdigest()))
        return pins

    def test_fixed_mask_uses_native_ras_and_checks_wmh_afterwards(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = np.ones(SHAPE, dtype=np.uint8)
            flair = root / "flair.nii.gz"
            nib.save(nib.Nifti1Image(data, np.eye(4)), flair)
            masked = mask_inferior_anterior(flair, {8, 9}, root)
            values = np.asarray(nib.load(masked).dataobj)
            self.assertFalse(values[:, 154:, :9].any())
            self.assertTrue(values[:, :154, :].all())
            self.assertTrue(values[:, :, 9:].all())
            self.assertEqual(mask_inferior_anterior(flair, {9}, root), flair)
            data[:, 154:, :9] = 0
            label = root / "label.nii.gz"
            nib.save(nib.Nifti1Image(data, np.eye(4)), label)
            self.assertEqual(verify_label_preservation(label, {8, 9}), 1)
            data[0, 154, 8] = 1
            nib.save(nib.Nifti1Image(data, np.eye(4)), label)
            with self.assertRaisesRegex(ValueError, "intersects selected WMH"):
                verify_label_preservation(label, {8, 9})

    def test_binary_sources_render_both_orders_with_anchor(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            row, flair = screen_case(root, "subject", self.fixture(root))
            self.assertEqual(row["source_doi"], DOI)
            self.assertEqual(row["source_directory"], "subject")
            self.assertEqual(row["eligible"], [(25, 26)])
            self.assertEqual(far(row, (25, 26)), (26, 27))
            views = list(render_rows(root, "test", row, flair, (25, 26), "near"))
            self.assertEqual([view["gold"] for view in views], ["RIGHT", "LEFT"])
            self.assertEqual(views[0]["scanner"], "UDES2")
            verify_images(root, views)

    def test_rejects_unexpected_nonbinary_label(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(ValueError, "binary UDES2"):
                screen_case(root, "subject", self.fixture(root, label=2))

    def test_image_verification_rejects_modified_raster(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            row, flair = screen_case(root, "subject", self.fixture(root))
            views = list(render_rows(root, "test", row, flair, (25, 26), "near"))
            image = root / views[0]["image"]
            image.write_bytes(image.read_bytes() + b"drift")
            with self.assertRaisesRegex(ValueError, "Image digest mismatch"):
                verify_images(root, views)
