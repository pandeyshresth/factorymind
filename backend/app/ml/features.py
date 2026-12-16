"""AI4I 2020 features.

LEAKAGE RULE: the TWF, HDF, PWF, OSF and RNF columns are failure *types*, i.e. the answer itself.
Using them as inputs makes the model look 100% accurate but useless in real life.
So only sensor values and engineered features are used.
"""
import numpy as np
import pandas as pd

LEAKY_COLUMNS = ["TWF", "HDF", "PWF", "OSF", "RNF"]
TARGET = "Machine failure"

RAW_MAP = {
    "Air temperature [K]": "air_temp",
    "Process temperature [K]": "process_temp",
    "Rotational speed [rpm]": "rpm",
    "Torque [Nm]": "torque",
    "Tool wear [min]": "tool_wear",
    "Type": "product_type",
}

FEATURES = ["air_temp", "process_temp", "rpm", "torque", "tool_wear",
            "temp_diff", "power_w", "wear_x_torque", "type_L", "type_M", "type_H"]


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.rename(columns=RAW_MAP)
    return df


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Input: columns air_temp, process_temp, rpm, torque, tool_wear, product_type."""
    out = pd.DataFrame(index=df.index)
    for c in ["air_temp", "process_temp", "rpm", "torque", "tool_wear"]:
        out[c] = df[c].astype(float)
    # Physics-based features (heat dissipation, power, overstrain)
    out["temp_diff"] = out["process_temp"] - out["air_temp"]
    out["power_w"] = out["torque"] * out["rpm"] * 2 * np.pi / 60
    out["wear_x_torque"] = out["tool_wear"] * out["torque"]
    t = df.get("product_type", pd.Series(["M"] * len(df), index=df.index)).astype(str).str.upper()
    for k in "LMH":
        out[f"type_{k}"] = (t == k).astype(float)
    return out[FEATURES]


def synthetic_ai4i(n: int = 10_000, seed: int = 42) -> pd.DataFrame:
    """Synthetic data like AI4I 2020, using the failure rules documented in the dataset paper.

    Download the real dataset from UCI (scripts/download_ai4i.py). This generator is only used
    when there is no internet, or in CI.
    """
    rng = np.random.default_rng(seed)
    ptype = rng.choice(["L", "M", "H"], size=n, p=[0.5, 0.3, 0.2])
    air = 300 + rng.normal(0, 2, n)
    proc = air + 10 + rng.normal(0, 1, n)
    rpm = np.clip(rng.normal(1540, 150, n), 1160, 2900)
    torque = np.clip(40 * 1540 / rpm + rng.normal(0, 6.5, n), 3.8, 77)  # roughly constant power
    wear_add = np.select([ptype == "H", ptype == "M"], [5, 3], 2)
    tool_wear = (rng.integers(0, 240, n) + wear_add).clip(0, 253)

    twf = (tool_wear >= 200) & (rng.random(n) < 0.03)
    hdf = ((proc - air) < 8.6) & (rpm < 1380)
    power = torque * rpm * 2 * np.pi / 60
    pwf = (power < 3500) | (power > 9000)
    limit = np.select([ptype == "L", ptype == "M"], [11000, 12000], 13000)
    osf = tool_wear * torque > limit
    rnf = rng.random(n) < 0.001
    failure = (twf | hdf | pwf | osf | rnf).astype(int)
    return pd.DataFrame({
        "UDI": np.arange(1, n + 1), "Type": ptype,
        "Air temperature [K]": air.round(1), "Process temperature [K]": proc.round(1),
        "Rotational speed [rpm]": rpm.round(0), "Torque [Nm]": torque.round(1),
        "Tool wear [min]": tool_wear, "Machine failure": failure,
        "TWF": twf.astype(int), "HDF": hdf.astype(int), "PWF": pwf.astype(int),
        "OSF": osf.astype(int), "RNF": rnf.astype(int),
    })
