import tempfile
import unittest
from io import BytesIO
from pathlib import Path

try:
    import nibabel as nib
    import numpy as np
    from PIL import Image

    from harness.core import digest
    from harness.tongji_pairs import (
        annotation,
        candidates,
        geometry,
        orders,
        pixels,
        render_pair,
        screen,
        unique_cases,
    )
except ModuleNotFoundError as e:
    if e.name not in {"nibabel", "numpy", "PIL"}:
        raise
    raise unittest.SkipTest("Optional MRI dependencies unavailable") from e


def synthetic(root, code):
    shape = (14, 10, 7)
    x, y, z = np.indices(shape)
    vox = (1 + x + 4 * y + 3 * z).astype(np.int16)
    codes = np.zeros(shape, dtype=np.uint8)
    codes[:10, :10, 2] = 1
    codes[9, :10, 2] = 3
    codes[:10, :9, 3] = 1
    codes[0, :5, 3] = 1
    codes[10, :5, 3] = 1
    codes[12, :10, 3] = 2
    labels = np.where(codes == 3, 1, codes).astype(np.uint8)
    volumes = {
        "flair": vox,
        "wmh_agreement": codes,
        "lesion_union": labels,
        "wmh_union": (labels == 1).astype(np.uint8),
    }
    files = {}
    paths = {}
    directory = root / "subjects" / code
    directory.mkdir(parents=True)
    for role, array in volumes.items():
        path = directory / f"{role}.nii.gz"
        img = nib.Nifti1Image(array, np.diag([-1.0, -1.0, 2.0, 1.0]))
        img.header.set_xyzt_units("mm")
        nib.save(img, path)
        files[role] = {
            "path": path.relative_to(root).as_posix(),
            "sha256": digest(path.read_bytes()),
        }
        paths[role] = path
    return {"kind": "two_observer", "subject": code, "files": files}, paths


class TongjiPairTests(unittest.TestCase):
    def test_challenge_cutoffs_and_adjacent_visibility(self):
        counts = [100, 100, 85, 101, 99, 85]
        visible = [True] * len(counts)
        valid = candidates(counts, 1, visible)
        self.assertIn((1, 2), valid)
        self.assertIn((3, 4), valid)
        self.assertNotIn((2, 3), valid)
        self.assertNotIn((1, 3), valid)
        self.assertTrue(all(0 < i < j < len(counts) - 1 for i, j in valid))
        self.assertEqual(candidates(counts, 0.05, visible), [])
        visible[2] = False
        self.assertEqual(candidates(counts, 1, visible), [])

    def test_consensus_mapping_rejects_inconsistent_sources(self):
        wmh = np.array([[[0, 1, 0, 1]]])
        coded = np.array([[[0, 1, 2, 3]]])
        full = np.array([[[0, 1, 2, 1]]])
        self.assertEqual(annotation(wmh, coded, full), [[0, 1, 0, 1], [0, 1, 0, 0]])
        for corrupted in (
            np.array([[[0, 1, 0, 3]]]),
            np.array([[[0, 1, 2, 0]]]),
            coded + 1,
        ):
            with self.assertRaises(ValueError):
                annotation(wmh, corrupted, full)

    def test_silver_and_duplicate_records_not_counted(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            first, _ = synthetic(root, "001")
            duplicate, _ = synthetic(root, "002")
            silver = {"subject": "003", "kind": "silver_variant"}
            cases, rows, excluded, dups = unique_cases(root, [first, duplicate, silver])
            self.assertEqual((len(cases), len(rows)), (1, 2))
            self.assertEqual(set(excluded), {"002", "003"})
            self.assertEqual(dups, {"002": "001"})
            duplicate["files"]["wmh_union"]["sha256"] = "bad"
            with self.assertRaisesRegex(ValueError, "integrity"):
                unique_cases(root, [first, duplicate])

    def test_orders_independent_of_input_sequence(self):
        codes = [str(i) for i in range(73)]
        assignment = orders(codes)
        self.assertEqual(assignment, orders(reversed(codes)))
        self.assertEqual(list(assignment.values()), ["ab", "ba"] * 36 + ["ab"])
        with self.assertRaises(ValueError):
            orders(codes + codes[:1])

    def test_center_and_context_pixel_identity_and_sensitivity(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            _, paths = synthetic(root, "001")
            row = screen("001", paths)
            self.assertEqual(row["eligible"], [(2, 3)])
            ab = render_pair(root, row, paths["flair"], (2, 3), "ab")
            ba = render_pair(root, row, paths["flair"], (2, 3), "ba")
            self.assertEqual(ab["view"], ba["back"])
            self.assertEqual(ab["back"], ba["view"])
            self.assertEqual((ab["gold"], ba["gold"]), ("LEFT", "RIGHT"))
            self.assertEqual(ab["unique_extra"], 2)
            self.assertEqual(ab["left_pixels"], 100)
            self.assertEqual(ab["right_pixels"], 95)
            self.assertEqual(ab["left_alt_pixels"], 10)
            self.assertEqual(ab["right_alt_pixels"], 0)
            self.assertLess(ab["left_core_mm2"], ab["right_core_mm2"])
            center = pixels((root / ab["back"]["image"]).read_bytes(), 1)
            stack = pixels((root / ab["context"]["image"]).read_bytes(), 3)
            self.assertTrue(np.array_equal(center[0], stack[0]))
            self.assertTrue(np.array_equal(center[0, 1], stack[1, 0]))
            self.assertTrue(np.array_equal(center[0, 0], stack[2, 1]))

    def test_grids_and_rasters_fail_closed(self):
        data = np.ones((9, 8, 7), dtype=np.uint8)
        ref = nib.Nifti1Image(data, np.eye(4))
        ref.header.set_xyzt_units("mm")
        bad = ref.affine.copy()
        bad[2, 3] = 0.25
        moved = nib.Nifti1Image(data, bad)
        moved.header.set_xyzt_units("mm")
        with self.assertRaisesRegex(ValueError, "mismatched"):
            geometry(ref, [moved])
        moved.header.set_xyzt_units("unknown")
        with self.assertRaisesRegex(ValueError, "geometry"):
            geometry(ref, [moved])
        for color in ((0, 0, 0), (1, 0, 1)):
            stream = BytesIO()
            Image.new("RGB", (768, 384), color).save(stream, format="PNG")
            with self.assertRaises(ValueError):
                pixels(stream.getvalue(), 1)
