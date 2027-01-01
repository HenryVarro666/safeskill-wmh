import gzip
import io
import struct
import unittest
import zipfile

from harness.tongji_data import parts, scrub_nifti


def nifti(endian, offset=384):
    data = bytearray(offset + 8)
    struct.pack_into(endian + "i", data, 0, 348)
    struct.pack_into(endian + "f", data, 108, offset)
    data[344:348] = b"n+1\0"
    data[4:8] = b"text"
    data[148:154] = b"secret"
    data[240:244] = b"aux!"
    data[328:334] = b"intent"
    data[348:352] = b"\1\0\0\0"
    data[353:358] = b"extra"
    data[offset:] = b"pixel123"
    return data


class TongjiDataTest(unittest.TestCase):
    def test_header_scrubbing_preserves_numeric_header_and_pixel_bytes(self):
        for endian in ("<", ">"):
            with self.subTest(endian=endian):
                original = nifti(endian)
                input_data = gzip.compress(original)
                clean = scrub_nifti(input_data)
                self.assertEqual(clean, scrub_nifti(input_data))
                self.assertFalse(clean[3] & 8)
                result = gzip.decompress(clean)
                self.assertEqual(result[:4], original[:4])
                self.assertEqual(result[32:148], original[32:148])
                self.assertEqual(result[252:328], original[252:328])
                self.assertEqual(result[344:348], b"n+1\0")
                for start, stop in ((4, 32), (148, 252), (328, 344), (348, 384)):
                    self.assertEqual(result[start:stop], bytes(stop - start))
                self.assertEqual(result[384:], b"pixel123")

    def test_rejects_unsupported_header_and_out_of_bounds_offset(self):
        for offset in (32.0, 352.5, 392.0, float("nan"), float("inf")):
            with self.subTest(offset=offset), self.assertRaisesRegex(ValueError, "offset"):
                raw = nifti("<")
                struct.pack_into("<f", raw, 108, offset)
                scrub_nifti(gzip.compress(raw))
        with self.assertRaisesRegex(ValueError, "NIfTI"):
            scrub_nifti(gzip.compress(bytes(16)))

    def test_archive_groups_by_directory_and_ignores_unsupported_members(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            z.writestr("folder-b/name_t2flair_rmskull.nii.gz", b"unread")
            z.writestr("folder-a/different_name_WMH1_union_rmskull_onlyWMHlabel.nii.gz", b"unread")
            z.writestr("folder-a/other_name_t2flair_rmskull.nii.gz", b"unread")
            z.writestr("folder-a/unstripped_OAXT2Flair.nii.gz", b"unread")
        with zipfile.ZipFile(data) as z:
            groups = parts(z)
        self.assertEqual([set(g) for g in groups], [{"flair", "wmh_union"}, {"flair"}])
