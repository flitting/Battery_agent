from ast import literal_eval
from functools import lru_cache
from pathlib import Path
import re

import matplotlib
import numpy as np
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_squared_error

matplotlib.use("Agg")
import matplotlib.pyplot as plt


ROOT_DIR = Path(__file__).resolve().parent
DEFAULT_CSV_PATH = ROOT_DIR / "data" / "SOH.csv"
AGENT_IMAGES_DIR = ROOT_DIR / "images"
DEFAULT_TRAINING_ROWS = 100


class SOHModel:
    """Fit and plot an SOH model from the first two columns of a CSV file."""

    def __init__(self, file_path, training_rows=None):
        self.file_path = Path(file_path)
        self.data = np.loadtxt(
            self.file_path,
            delimiter=",",
            skiprows=1,
            ndmin=2,
        )
        if self.data.shape[0] == 0 or self.data.shape[1] < 2:
            raise ValueError("SOH data must contain cycle index and SOH columns.")

        self.train(training_rows)

    def train(self, training_rows=None):
        """Fit the model with all rows or the requested leading data rows."""
        self.training_rows = self._training_row_count(training_rows)
        training_data = self.data[: self.training_rows]
        self.cycle_index = training_data[:, 0]
        self.soh = training_data[:, 1]
        self.smoothed_soh = self._rolling_median(self.soh, window=5)
        self.params = self._fit_parameters(self.cycle_index, self.smoothed_soh)
        return self

    def _training_row_count(self, training_rows):
        if training_rows is None:
            return self.data.shape[0]
        if not isinstance(training_rows, int) or training_rows < 1:
            raise ValueError("training_rows must be a positive integer.")
        if training_rows > self.data.shape[0]:
            raise ValueError(
                f"training_rows cannot exceed the {self.data.shape[0]} data rows."
            )
        return training_rows

    @staticmethod
    def _rolling_median(values, window):
        if window % 2 == 0:
            raise ValueError("Rolling median window must be odd.")

        edge_width = window // 2
        padded_values = np.pad(values, (edge_width, edge_width), mode="edge")
        windows = np.lib.stride_tricks.sliding_window_view(padded_values, window)
        return np.median(windows, axis=1)

    @staticmethod
    def _features(cycle_index, b, alpha):
        saturation = 1 - np.exp(-b * cycle_index)
        degradation = -np.power(cycle_index, alpha)
        return np.column_stack((saturation, degradation))

    @classmethod
    def _search_parameters(cls, cycle_index, soh, b_values, alpha_values):
        best_fit = None
        regression = LinearRegression(positive=True)

        # With fixed b and alpha, SOH0, A, and k are linear regression parameters.
        for b in b_values:
            for alpha in alpha_values:
                features = cls._features(cycle_index, b, alpha)
                regression.fit(features, soh)
                predictions = regression.predict(features)
                mse = mean_squared_error(soh, predictions)

                if best_fit is None or mse < best_fit["mse"]:
                    best_fit = {
                        "b": b,
                        "alpha": alpha,
                        "soh0": regression.intercept_,
                        "A": regression.coef_[0],
                        "k": regression.coef_[1],
                        "mse": mse,
                    }

        if best_fit is None:
            raise ValueError("Parameter search needs at least one b and alpha value.")
        return best_fit

    @classmethod
    def _fit_parameters(cls, cycle_index, soh):
        coarse_fit = cls._search_parameters(
            cycle_index,
            soh,
            b_values=np.logspace(-4, 0, 120),
            alpha_values=np.linspace(0.2, 3.0, 100),
        )

        log_b = np.log10(coarse_fit["b"])
        alpha = coarse_fit["alpha"]
        return cls._search_parameters(
            cycle_index,
            soh,
            b_values=np.logspace(
                max(-4, log_b - 0.08),
                min(0, log_b + 0.08),
                100,
            ),
            alpha_values=np.linspace(
                max(0.2, alpha - 0.08),
                min(3.0, alpha + 0.08),
                100,
            ),
        )

    def predict(self, cycle_index):
        cycle_index = np.asarray(cycle_index, dtype=float)
        return (
            self.params["soh0"]
            + self.params["A"] * (1 - np.exp(-self.params["b"] * cycle_index))
            - self.params["k"] * np.power(cycle_index, self.params["alpha"])
        )

    def plot(
        self,
        output_path=None,
        max_cycle=None,
        label_cycles=None,
        cycle_range=None,
    ):
        """Save a training comparison or longer prediction plot."""
        if output_path is None:
            output_path = self.file_path.with_name("soh_prediction.png")
        output_path = Path(output_path)

        if cycle_range is not None and max_cycle is not None:
            raise ValueError("Use max_cycle or cycle_range, not both.")

        if cycle_range is not None:
            start_cycle, end_cycle = cycle_range
            model_index = np.arange(start_cycle, end_cycle + 1, dtype=float)
            first_cycle = int(self.cycle_index[0])
            last_cycle = int(self.cycle_index[-1])
            actual_label = f"Actual SOH ({first_cycle}-{last_cycle})"
            model_label = f"Model prediction ({start_cycle}-{end_cycle})"
            title = f"SOH Prediction from First {self.training_rows} Cycles"
        elif max_cycle is None:
            model_index = self.cycle_index
            actual_label = "Actual SOH"
            model_label = "Model SOH"
            title = f"Actual and Model SOH for First {self.training_rows} Cycles"
        else:
            if not isinstance(max_cycle, int) or max_cycle < 1:
                raise ValueError("max_cycle must be a positive integer.")
            model_index = np.arange(1, max_cycle + 1, dtype=float)
            first_cycle = int(self.cycle_index[0])
            last_cycle = int(self.cycle_index[-1])
            actual_label = f"Actual SOH ({first_cycle}-{last_cycle})"
            model_label = f"Model prediction (1-{max_cycle})"
            title = f"SOH Prediction from First {self.training_rows} Cycles"

        plt.figure(figsize=(10, 5))
        plt.plot(
            self.cycle_index,
            self.soh,
            marker="o",
            linewidth=1.2,
            markersize=3,
            label=actual_label,
        )
        plt.plot(model_index, self.predict(model_index), linewidth=2, label=model_label)
        if label_cycles is not None:
            label_cycles = np.atleast_1d(np.asarray(label_cycles, dtype=float))
            label_soh = self.predict(label_cycles)
            plt.scatter(
                label_cycles,
                label_soh,
                color="tab:red",
                zorder=3,
                label="Labelled predictions",
            )
            for cycle, soh_value in zip(label_cycles, label_soh):
                plt.annotate(
                    f"Cycle {cycle:g}\nSOH {soh_value:.6f}",
                    (cycle, soh_value),
                    xytext=(-10, 10),
                    textcoords="offset points",
                    ha="right",
                    bbox={
                        "boxstyle": "round,pad=0.25",
                        "facecolor": "white",
                        "edgecolor": "tab:red",
                        "alpha": 0.8,
                    },
                )
        plt.title(title)
        plt.xlabel("Cycle index")
        plt.ylabel("SOH")
        plt.grid(True, alpha=0.3)
        plt.legend()
        plt.tight_layout()
        plt.savefig(output_path, dpi=150)
        plt.close()
        return output_path


def model_predict(index):
    """Return the SOH prediction for one cycle index from the router contract."""
    cycle_index = _cycle_index(index, field_name="index")
    prediction = _agent_model().predict(np.array([cycle_index], dtype=float))
    return float(prediction[0])


def model_plot(range_tuple, labelled_points, *, conversation_id=None):
    """Save a router-requested SOH plot under images/ and return its path."""
    cycle_range = _cycle_range(range_tuple)
    label_cycles = _labelled_points(labelled_points)
    output_path = _agent_image_path(conversation_id, cycle_range)

    _agent_model().plot(
        output_path,
        label_cycles=label_cycles,
        cycle_range=cycle_range,
    )
    return output_path.relative_to(ROOT_DIR).as_posix()


@lru_cache(maxsize=1)
def _agent_model():
    return SOHModel(DEFAULT_CSV_PATH, training_rows=DEFAULT_TRAINING_ROWS)


def _literal_value(value, field_name):
    if not isinstance(value, str):
        return value

    try:
        return literal_eval(value)
    except (SyntaxError, ValueError) as exc:
        raise ValueError(f"{field_name} must be a Python literal.") from exc


def _cycle_index(value, *, field_name):
    value = _literal_value(value, field_name)
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise ValueError(f"{field_name} must be an integer cycle index.")
    if value < 0:
        raise ValueError(f"{field_name} must be a non-negative cycle index.")
    return int(value)


def _cycle_range(value):
    value = _literal_value(value, "range_tuple")
    if not isinstance(value, tuple) or len(value) != 2:
        raise ValueError("range_tuple must be a two-item tuple.")

    start_cycle = _cycle_index(value[0], field_name="range_tuple start")
    end_cycle = _cycle_index(value[1], field_name="range_tuple end")
    if end_cycle < start_cycle:
        raise ValueError("range_tuple end must not be smaller than its start.")
    return start_cycle, end_cycle


def _labelled_points(value):
    value = _literal_value(value, "labelled_points")
    if not isinstance(value, list):
        raise ValueError("labelled_points must be a list.")
    return [
        _cycle_index(cycle_index, field_name="labelled_points item")
        for cycle_index in value
    ]


def _agent_image_path(conversation_id, cycle_range):
    AGENT_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    start_cycle, end_cycle = cycle_range
    safe_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(conversation_id or "conversation"))
    safe_id = safe_id.strip("._")[:80] or "conversation"
    return AGENT_IMAGES_DIR / f"soh_prediction_{safe_id}_{start_cycle}_{end_cycle}.png"


def main():
    csv_path = Path(__file__).resolve().parent / "data" / "SOH.csv"
    model = SOHModel(csv_path, training_rows=100)

    cycle_index = model.cycle_index
    soh = model.soh
    soh_500, soh_1000 = model.predict(np.array([500.0, 1000.0]))

    plt.figure(figsize=(10, 5))
    plt.plot(
        cycle_index,
        soh,
        marker="o",
        linewidth=1.2,
        markersize=3,
        label="Actual SOH",
    )
    plt.title("SOH for First 100 Cycles")
    plt.xlabel("Cycle index")
    plt.ylabel("SOH")
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()

    first_100_output_path = Path(__file__).resolve().parent / "soh_first_100_cycles.png"
    plt.savefig(first_100_output_path, dpi=150)
    plt.close()

    first_100_comparison_output_path = (
        Path(__file__).resolve().parent / "soh_first_100_model_comparison.png"
    )
    first_100_comparison_output_path = model.plot(first_100_comparison_output_path)

    prediction_output_path = Path(__file__).resolve().parent / "soh_prediction.png"
    prediction_output_path = model.plot(
        prediction_output_path,
        max_cycle=1000,
        label_cycles=(500, 1000),
    )

    print(f"Saved first 100 cycles plot to {first_100_output_path}")
    print(f"Saved first 100 comparison plot to {first_100_comparison_output_path}")
    print(f"Saved prediction plot to {prediction_output_path}")
    print(f"Predicted SOH at cycle 500: {soh_500:.6f}")
    print(f"Predicted SOH at cycle 1000: {soh_1000:.6f}")


if __name__ == "__main__":
    main()
