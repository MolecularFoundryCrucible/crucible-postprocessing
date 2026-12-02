"""Aggregation of in-situ spectra: one wavelength x time table per sample folder."""

import logging
import os
from datetime import datetime

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

logger = logging.getLogger(__name__)

HEADER_ROWS = 30


def parse_time(path):
    """Acquisition time from a file name ending in _HH-MM-SS-ffffff.txt, else None."""
    try:
        return datetime.strptime(os.path.basename(path).split(".txt")[0].split("_")[-1], "%H-%M-%S-%f")
    except ValueError:
        logger.error("Failed to parse time from %s", path)
        return None


def sample_folders(root):
    """Sample name to folder for every folder under `root` holding .txt spectra.

    A sample's name is its folder path relative to `root`, with / replaced by _.
    """
    found = {}
    for folder, _, files in os.walk(root):
        if any(f.endswith("txt") for f in files):
            found[os.path.relpath(folder, root).replace(os.sep, "_")] = folder
    return found


def extract_sample(folder):
    """The spectra of one folder as a wavelength x seconds-since-first-spectrum table, or None."""
    files = [os.path.join(folder, f) for f in os.listdir(folder) if f.endswith(".txt")]
    times = {f: parse_time(f) for f in files}
    times = {f: t for f, t in times.items() if t is not None}
    if not times:
        return None
    start = min(times.values())

    columns = []
    for path, time in times.items():
        try:
            column = pd.read_csv(path, skiprows=HEADER_ROWS, sep="\t", names=["wl", str((time - start).total_seconds())])
            columns.append(column.set_index("wl"))
        except Exception as error:
            logger.error("Failed to read %s: %s", path, error)
    if not columns:
        return None

    df = pd.concat(columns, axis=1)
    df = df.loc[:, ~df.columns.duplicated(keep="first")]
    return df.reindex([str(x) for x in sorted(float(c) for c in df.columns)], axis=1)


def write_sample(sample, df, measurement, outdir):
    """Write the table four ways plus a 2D plot; returns (files, plot or None)."""
    paths = {k: os.path.join(outdir, f"{sample}_{k}.csv") for k in ("dataframe", "array", "time_array", "wl_array")}
    df.to_csv(paths["dataframe"])
    df.to_csv(paths["array"], header=None, index=False)
    pd.DataFrame({"timediff": df.columns}).to_csv(paths["time_array"], header=None, index=False)
    pd.DataFrame({"wl": df.index}).to_csv(paths["wl_array"], header=None, index=False)
    files = list(paths.values())

    plot = None
    if df.shape[1] > 1:
        plot = plot_sample(sample, df, measurement, outdir)
        files.append(plot)
    return files, plot


def plot_sample(sample, df, measurement, outdir):
    """Contour plot of the spectra against time: absorbance for UV-vis, else intensity against energy."""
    y = np.array(df.index)
    x = np.array([float(c) for c in df.columns])
    z = np.where(df.to_numpy() <= 0, 0, df.to_numpy())

    if "uv-vis" in measurement.lower():
        z = -np.log10(z / 100)
        y_label = "Wavelength (nm)"
    else:
        y = 1240 / y
        # Jacobian transformation from wavelength to energy: divide by E^2.
        z = z / y[:, None] / y[:, None]
        y, z = np.flip(y), np.flip(z, axis=0)
        y_label = "Energy (eV)"

    name = f"{sample}_2D_Plot"
    fig = Figure()
    FigureCanvasAgg(fig)
    ax = fig.add_subplot()
    contour = ax.contourf(x, y, z, 20, cmap="jet")
    fig.colorbar(contour, ax=ax).ax.set_ylabel("Intensity (a.u.)")
    ax.set_xlabel("Time (s)")
    ax.set_ylabel(y_label)
    ax.set_title(name)
    path = os.path.join(outdir, f"{name}.png")
    fig.savefig(path)
    return path
