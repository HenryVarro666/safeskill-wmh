import unittest
from importlib.util import find_spec

if any(find_spec(dep) is None for dep in ("numpy", "nibabel", "PIL")):
    raise unittest.SkipTest("Optional imaging checks require requirements-data.txt")

import numpy as np

from harness.salience import compare_panels, component_sizes, panel_proxies


class SalienceTests(unittest.TestCase):
    def test_diagonal_neighbors_connect_without_wraparound(self):
        wmh = np.array(
            [
                [True, False, False, True],
                [False, True, False, False],
                [False, False, True, False],
            ]
        )
        self.assertEqual(sorted(component_sizes(wmh)), [1, 3])

    def test_proxies_exclude_label_two_and_use_unwindowed_intensity(self):
        annotation = np.array([[1, 0, 2, 0, 1], [0, 1, 0, 0, 0]])
        intensity = np.array([[15, 0, 9000, 0, 40], [0, 80, 0, 0, 0]])
        self.assertEqual(
            panel_proxies(annotation, intensity, expected_pixels=3, pixel_mm2=0.5),
            {"largest": 1.0, "count": 2, "brightness": 45.0},
        )

    def test_rejects_count_mismatch_or_empty_slice(self):
        for annotation, expected in ((np.array([[1, 0]]), 2), (np.array([[0, 2]]), 0)):
            with (
                self.subTest(expected=expected),
                self.assertRaisesRegex(ValueError, "count"),
            ):
                panel_proxies(annotation, np.zeros_like(annotation), expected, 1.0)

    def test_rejects_nonfinite_intensity_inside_mask(self):
        with self.assertRaisesRegex(ValueError, "Nonfinite"):
            panel_proxies(np.array([[1]]), np.array([[np.nan]]), 1, 1.0)

    def test_compares_each_proxy_independently(self):
        self.assertEqual(
            compare_panels(
                {"largest": 5.0, "count": 2, "brightness": 12.0},
                {"largest": 4.0, "count": 3, "brightness": 12.0},
            ),
            {"largest": "LEFT", "count": "RIGHT", "brightness": "TIE"},
        )


if __name__ == "__main__":
    unittest.main()
