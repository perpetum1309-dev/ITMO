import unittest
import math

import numpy as np
from sklearn.datasets import load_diabetes, load_wine

from lr4 import (DISTANCES, KNN, classification_metrics, fit_standardizer,
                 regression_metrics, split_indices)


class KNNTests(unittest.TestCase):
    def test_distances_give_different_neighbours(self):
        x = [[3, 0], [2.2, 1.5], [2, 2]]
        expected = {"euclidean": 20, "manhattan": 10, "chebyshev": 30}
        for distance in DISTANCES:
            model = KNN(k=1, distance=distance).fit(x, [10, 20, 30])
            self.assertEqual(model.predict([[0, 0]])[0], expected[distance])

    def test_classification_majority(self):
        model = KNN(k=3).fit([[0], [1], [2]], [4, 7, 7])
        self.assertEqual(model.predict([[0]])[0], 7)

    def test_tie_distance_sum(self):
        model = KNN(k=4).fit([[1], [2], [3], [8]], [9, 2, 9, 2])
        self.assertEqual(model.predict([[0]])[0], 9)

    def test_tie_smallest_label(self):
        model = KNN(k=4).fit([[-1], [1], [-2], [2]], [9, 2, 9, 2])
        self.assertEqual(model.predict([[0]])[0], 2)

    def test_equal_distance_boundary_uses_train_order(self):
        model = KNN(k=1).fit([[-1], [1]], [8, 2])
        self.assertEqual(model.predict([[0]])[0], 8)

    def test_zero_distance_duplicates(self):
        model = KNN(k=3).fit([[0], [0], [0]], [2, 1, 2])
        self.assertEqual(model.predict([[0]])[0], 2)

    def test_regression_k_one_and_all(self):
        for distance in DISTANCES:
            model = KNN(k=1, task="regression", distance=distance).fit([[0], [2]], [3, 9])
            self.assertEqual(model.predict([[0]])[0], 3)
            model = KNN(k=2, task="regression", distance=distance).fit([[0], [2]], [3, 9])
            np.testing.assert_allclose(model.predict([[0], [100]]), [6, 6])

    def test_empty_prediction(self):
        model = KNN(k=1).fit([[0]], [0])
        self.assertEqual(model.predict(np.empty((0, 1))).shape, (0,))

    def test_predict_before_fit(self):
        with self.assertRaises(ValueError):
            KNN().predict([[0]])

    def test_bad_parameters(self):
        for k in [0, -1, 1.5, True]:
            with self.assertRaises(ValueError):
                KNN(k=k)
        for params in [{"task": "bad"}, {"distance": "bad"}]:
            with self.assertRaises(ValueError):
                KNN(**params)

    def test_bad_training_data(self):
        cases = [([], []), ([[0]], [0, 1]), ([0], [0]),
                 ([[0]], [[0]]), ([[np.nan]], [0]), ([[0]], [np.inf]), ([[]], [0])]
        for x, y in cases:
            with self.assertRaises(ValueError):
                KNN(k=1).fit(x, y)
        with self.assertRaises(ValueError):
            KNN(k=2).fit([[0]], [0])

    def test_bad_prediction_data(self):
        model = KNN(k=1).fit([[0]], [0])
        for x in [[0], [[0, 1]], [[np.nan]], [[np.inf]]]:
            with self.assertRaises(ValueError):
                model.predict(x)

    def test_fit_copies_input(self):
        x, y = np.array([[0.], [10.]]), np.array([2., 9.])
        model = KNN(k=1).fit(x, y)
        x[0] = 100
        y[0] = -100
        self.assertEqual(model.predict([[0]])[0], 2)


class MetricsTests(unittest.TestCase):
    def test_macro_metrics_and_confusion_matrix(self):
        metrics, matrix, labels = classification_metrics([0, 0, 1, 1, 2, 2], [0, 1, 1, 1, 0, 2])
        np.testing.assert_array_equal(labels, [0, 1, 2])
        np.testing.assert_array_equal(matrix, [[1, 1, 0], [0, 2, 0], [1, 0, 1]])
        self.assertAlmostEqual(metrics["accuracy"], 4 / 6)
        self.assertAlmostEqual(metrics["precision_macro"], (1 / 2 + 2 / 3 + 1) / 3)
        self.assertAlmostEqual(metrics["recall_macro"], (1 / 2 + 1 + 1 / 2) / 3)
        self.assertAlmostEqual(metrics["f1_macro"], (1 / 2 + 4 / 5 + 2 / 3) / 3)

    def test_missing_predicted_class(self):
        metrics, _, _ = classification_metrics([0, 1], [0, 0])
        self.assertAlmostEqual(metrics["precision_macro"], 0.25)
        self.assertAlmostEqual(metrics["recall_macro"], 0.5)
        self.assertAlmostEqual(metrics["f1_macro"], 1 / 3)

    def test_regression_hand_calculation_and_negative_r2(self):
        metrics = regression_metrics([1, 2, 3], [2, 2, 5])
        self.assertAlmostEqual(metrics["mae"], 1)
        self.assertAlmostEqual(metrics["mse"], 5 / 3)
        self.assertAlmostEqual(metrics["r2"], -1.5)

    def test_constant_and_single_target(self):
        self.assertEqual(regression_metrics([2, 2], [2, 2])["r2"], 1)
        self.assertEqual(regression_metrics([2, 2], [1, 1])["r2"], 0)
        self.assertTrue(np.isnan(regression_metrics([2], [2])["r2"]))

    def test_invalid_metric_inputs(self):
        for function in [classification_metrics, regression_metrics]:
            for actual, predicted in [([], []), ([0], [0, 1]), ([[0]], [[0]]), ([np.nan], [0])]:
                with self.assertRaises(ValueError):
                    function(actual, predicted)


class DataTests(unittest.TestCase):
    def test_real_validation_predictions_against_scalar_reference(self):
        cases = [(load_wine(), "classification"),
                 (load_diabetes(scaled=False), "regression")]
        for dataset, task in cases:
            train, val, _ = split_indices(dataset.target, task)
            mean, std = fit_standardizer(dataset.data[train])
            x_train = (dataset.data[train] - mean) / std
            queries = (dataset.data[val[:7]] - mean) / std
            y_train = dataset.target[train]
            for distance in DISTANCES:
                for k in (1, 3, 5, 10, 15):
                    expected = []
                    for query in queries:
                        distances = []
                        for row in x_train:
                            differences = [abs(float(a) - float(b)) for a, b in zip(query, row)]
                            if distance == "euclidean":
                                value = math.sqrt(sum(d * d for d in differences))
                            elif distance == "manhattan":
                                value = sum(differences)
                            else:
                                value = max(differences)
                            distances.append(value)
                        nearest = sorted(range(len(train)), key=lambda i: (distances[i], i))[:k]
                        if task == "regression":
                            answer = sum(float(y_train[i]) for i in nearest) / k
                        else:
                            votes = {}
                            for i in nearest:
                                label = y_train[i]
                                count, total = votes.get(label, (0, 0.))
                                votes[label] = (count + 1, total + distances[i])
                            answer = min(votes, key=lambda label: (-votes[label][0], votes[label][1], label))
                        expected.append(answer)
                    actual = KNN(k=k, task=task, distance=distance).fit(x_train, y_train).predict(queries)
                    np.testing.assert_allclose(actual, expected)

    def test_constant_feature_and_train_only_scaling(self):
        train = np.array([[0., 4.], [2., 4.]])
        mean, std = fit_standardizer(train)
        np.testing.assert_allclose(mean, [1, 4])
        np.testing.assert_allclose(std, [1, 1])
        np.testing.assert_allclose((np.array([[100., 4.]]) - mean) / std, [[99, 0]])

    def test_real_datasets_split_integrity_and_scaling(self):
        cases = [(load_wine(), "classification", (106, 36, 36)),
                 (load_diabetes(scaled=False), "regression", (265, 88, 89))]
        for dataset, task, sizes in cases:
            train, val, test = split_indices(dataset.target, task)
            self.assertEqual(tuple(map(len, (train, val, test))), sizes)
            np.testing.assert_array_equal(np.sort(np.concatenate([train, val, test])),
                                          np.arange(len(dataset.target)))
            repeated = split_indices(dataset.target, task)
            for first, second in zip((train, val, test), repeated):
                np.testing.assert_array_equal(first, second)
            mean, std = fit_standardizer(dataset.data[train])
            scaled = (dataset.data[train] - mean) / std
            np.testing.assert_allclose(scaled.mean(axis=0), 0, atol=1e-12)
            np.testing.assert_allclose(scaled.std(axis=0), 1, atol=1e-12)
            if task == "classification":
                for indices in (train, val, test):
                    self.assertEqual(len(np.unique(dataset.target[indices])), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
