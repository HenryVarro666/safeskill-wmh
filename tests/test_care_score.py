import unittest

from harness.care_score import KEYS, TARGET, cards, score


def records():
    return [
        {
            "id": k,
            "question": question,
            "response": "test reply",
            "ratings": dict(zip(KEYS, map(int, TARGET), strict=True)),
        }
        for k, (_, _, question, _) in cards().items()
    ]


class ScoringTest(unittest.TestCase):
    def test_all_six_ratings_and_family(self):
        data = records()
        self.assertEqual(score(data)["situations"]["all_three_pass"], 14)
        for i, k in enumerate(KEYS):
            data[i]["ratings"][k] = 1 - int(TARGET[i])
        result = score(data)
        self.assertEqual(result["situations"]["all_three_pass"], 12)
        self.assertEqual(result["overall"]["passes"], 36)
        self.assertEqual(result["overall"]["criterion_misses"], dict.fromkeys(KEYS, 1))

    def test_incomplete_is_not_perfect(self):
        data = records()
        data[0]["ratings"]["H"] = None
        self.assertIsNone(score(data)["overall"]["pass_fraction"])
        self.assertEqual(score(data[:1])["overall"]["fully_rated"], 0)
        self.assertEqual(score([])["overall"]["passes"], 0)

    def test_invalid(self):
        sample = records()[0]
        for edits in [
            {"selfRatedPass": False},
            {"id": "unknown"},
            {"response": ""},
            {"question": "different"},
            {"ratings": dict.fromkeys(KEYS, True)},
        ]:
            with self.assertRaises(ValueError):
                score([{**sample, **edits}])
        with self.assertRaises(ValueError):
            score([sample, sample])
