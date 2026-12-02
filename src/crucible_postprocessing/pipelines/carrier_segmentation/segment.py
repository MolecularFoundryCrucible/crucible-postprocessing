"""Carrier image segmentation (ported from cimseg): cut a 4x4 sample carrier photo into one image per well."""

import logging
import os
from itertools import combinations

import numpy as np
from scipy.signal import find_peaks
from scipy.stats import linregress
from skimage import color, io, measure, morphology, transform

logger = logging.getLogger(__name__)


def number_to_well(n):
    """Convert number 0-15 to well position (A1, A2, ..., D4)."""
    if not 0 <= n <= 15:
        raise ValueError("Number must be between 0 and 15")
    return f"{chr(65 + n // 4)}{n % 4 + 1}"


def get_tilt_angle(binary):
    
    # Label connected components in the binary image
    label_image, num_labels = measure.label(binary, connectivity=2, return_num=True)

    # Find contours of the largest labeled region
    largest_region = np.argmax(np.bincount(label_image.flatten())[1:]) + 1
    contour = measure.find_contours(label_image == largest_region, 0.5)[0]
    
    # Select points on the left side of the contour
    left_x_threshold = np.min(contour[:, 1]) + 10
    left_side = contour[contour[:, 1] < left_x_threshold]
    
    
    # Fit a line to the left side points
    x_left = left_side[:, 1]
    y_left = left_side[:, 0]
    
    # Use linear regression to fit a line
    slope, intercept, r_value, p_value, std_err = linregress(x_left, y_left)
    
    # Calculate the angle in degrees
    angle_degrees = np.arctan(slope) * (180.0 / np.pi)
    
    ang2rotate = -np.sign(angle_degrees)*(90-np.abs(angle_degrees))
    
    return ang2rotate

def isolate_carrier(image, threshold=0.31, max_object_size=500**2,
                    rotate=False):

    """Detect the black holder frame and crop to the central region."""
    image_array = image.copy()
    
    # Convert to grayscale
    gray = color.rgb2gray(image_array)
    
    # Thresholding to detect the black holder (frame)
    binary = gray < threshold
    
    # Remove small objects
    binary = morphology.remove_small_objects(binary, max_size=max_object_size)
    binary = morphology.remove_small_holes(binary, max_size=512)
    
    if rotate:
        tilt_deg  = get_tilt_angle(binary)
        logger.info("Tilt: %s", tilt_deg)
        
        binary      = transform.rotate(binary, tilt_deg)
        image_array = transform.rotate(image_array, tilt_deg)
    
    # Remove outside area anyway
    left   = np.where(binary.sum(axis=0) >0)[0][0]
    right  = np.where(binary.sum(axis=0) >0)[0][-1]
    top    = np.where(binary.sum(axis=1) >0)[0][0]
    bottom = np.where(binary.sum(axis=1) >0)[0][-1]
    
    image_array = image_array[top:bottom,left:right]
    
    return image_array


def find_horizontal_peaks(gray_image, bar_height=20, bar_width=2000, 
                          peak_height=0.6, peak_distance=400,
                          middle_start=500, middle_end=3000):
    """
    Slide a horizontal bar along y-axis and find the 3 middle peaks.
    
    Returns:
        three_peaks: array of y-positions of the 3 peaks
        intensity_diffs: full intensity difference array
    """
    height, width = gray_image.shape
    
    # Center x position
    x_center = width // 2
    bar_x_start = max(0, x_center - bar_width // 2)
    bar_x_end = min(width, x_center + bar_width // 2)
    
    # Array to store intensity differences
    intensity_diffs = []
    
    # Slide the bar along y-axis
    for y in range(height - bar_height + 1):
        # Extract the region where the bar would be
        bar_region = gray_image[y:y+bar_height, bar_x_start:bar_x_end]
        
        # Calculate mean absolute difference from white
        diff = np.mean(np.abs(bar_region.astype(float) - 1))
        
        intensity_diffs.append(diff)
    
    intensity_diffs = 1 - np.array(intensity_diffs)
    
    # Find all peaks in the data
    peaks, _ = find_peaks(intensity_diffs, height=peak_height, distance=peak_distance)

    # Filter peaks to only those in the middle region
    middle_peaks = peaks[(peaks >= middle_start) & (peaks <= middle_end)]

    # Select the 3 most evenly-spaced peaks (physical crosses are equidistant)
    # whose match intensities are also mutually consistent (a real cross row
    # matches the bar equally well at each of the 3 rows, whereas unrelated
    # features like a printed label can coincidentally tie on spacing).
    # Among ties, prefer triplets whose extrapolated outer boundaries stay
    # within the image, since an out-of-bounds boundary means the wrong
    # interior triplet was picked (e.g. a tray with an extra evenly-spaced
    # cross row upstream of the true 3 interior rows).
    if len(middle_peaks) <= 3:
        three_peaks = middle_peaks
    else:
        best_key = None
        best_triplet = middle_peaks[:3]
        for triplet in combinations(middle_peaks, 3):
            spacings = np.diff(triplet)
            spacing_cv = np.std(spacings) / np.mean(spacings)
            heights = intensity_diffs[list(triplet)]
            height_cv = np.std(heights) / np.mean(heights)
            spacing = np.mean(spacings)
            out_of_bounds = (triplet[0] - spacing < 0) or (triplet[-1] + spacing > height)
            key = (out_of_bounds, spacing_cv + height_cv)
            if best_key is None or key < best_key:
                best_key = key
                best_triplet = triplet
        three_peaks = np.array(sorted(best_triplet))

    return three_peaks, intensity_diffs


def create_cross_mask(size=400, width=20):
    """Create a cross mask with specified size and arm width."""
    mask = np.zeros((size, size), dtype=bool)
    center = size // 2
    half_width = width // 2
    
    # Make cross black (0.0) - inverted so cross is darker
    mask[:, center-half_width:center+half_width] = True
    mask[center-half_width:center+half_width, :] = True
    
    return mask


def find_cross_peaks_at_y(gray_image, y_positions, cross_size=400, cross_width=20,
                          peak_height=0.6, peak_distance=100):
    """
    Slide a cross mask along x-axis at specified y-positions and find the top 3 cross peaks per y-position.
    Returns up to 3 crosses at each y-position (similar to how find_horizontal_peaks works for y-axis).

    Args:
        gray_image: grayscale image
        y_positions: array of y-coordinates where to slide the cross
        cross_size: size of the cross mask
        cross_width: width of cross arms in pixels
        peak_height: minimum peak height
        peak_distance: minimum distance between peaks

    Returns:
        cross_coordinates: array of (x, y) coordinates, 3 per y-position, sorted by y then x
    """
    # Create the cross mask (white cross on black background)
    cross_mask = create_cross_mask(cross_size, cross_width)
    mask_height, mask_width = cross_mask.shape
    half_height = mask_height // 2
    half_width = mask_width // 2

    cross_coordinates = []

    for peak_y in y_positions:
        intensity_x = []

        # Determine y range for the cross (centered at peak_y)
        y_start = peak_y - half_height
        y_end = peak_y + half_height

        # Skip if cross doesn't fit in image
        if y_start < 0 or y_end > gray_image.shape[0]:
            logger.warning("Cross at y=%s doesn't fit in image, skipping", peak_y)
            continue

        # Slide the cross along x-axis
        for x in range(gray_image.shape[1] - mask_width + 1):
            x_start = x
            x_end = x + mask_width

            # Extract the region where cross would be placed
            region = gray_image[y_start:y_end, x_start:x_end]

            # Calculate mean absolute difference (same strategy as horizontal bar)
            diff = np.mean(np.abs(region.astype(float) - 1)[cross_mask])

            intensity_x.append(diff)

        # Convert to numpy array and invert (same as horizontal bar: 1 - diff)
        intensity_x = 1 - np.array(intensity_x)

        # Find peaks in the intensity array
        peaks_x, _ = find_peaks(intensity_x, height=peak_height, distance=peak_distance)

        # Select the 3 brightest peaks in x. Unlike the y-direction (where a bright
        # false positive can appear at the frame edge), the x false positives are
        # always the outer frame walls which are dimmer than the true crosses.
        crosses_at_this_y = []
        for peak_idx in peaks_x:
            x_coord = peak_idx + half_width
            crosses_at_this_y.append((x_coord, peak_y, intensity_x[peak_idx]))

        crosses_at_this_y.sort(key=lambda c: c[2], reverse=True)
        for x_coord, y_coord, _ in crosses_at_this_y[:3]:
            cross_coordinates.append((x_coord, y_coord))
    
    if not cross_coordinates:
        return np.empty((0, 2), dtype=int)

    cross_coordinates = np.array(cross_coordinates)
    sorted_indices = np.lexsort((cross_coordinates[:, 0], cross_coordinates[:, 1]))
    return cross_coordinates[sorted_indices]


def carrier2samples(image, threshold=0.31, max_object_size=500**2, bar_height=20, bar_width=2000,
                     peak_height=0.6, peak_distance=400, middle_start=500, middle_end=3000,
                     cross_size=400, cross_width=20, rotate=False):
    """
    Extract 16 segments from a tray image using cross detection for grid alignment.

    Parameters
    ----------
    image : ndarray or str
        Input tray image (RGB or grayscale) or path to image file
    threshold : float, optional
        Threshold for holder detection (default: 0.31)
    max_object_size : int, optional
        Maximum object size for noise removal (default: 500)
    bar_height : int, optional
        Height of horizontal scan bar (default: 20)
    bar_width : int, optional
        Width of horizontal scan bar (default: 2000)
    peak_height : float, optional
        Minimum peak height for detection (default: 0.6)
    peak_distance : int, optional
        Minimum distance between peaks (default: 400)
    middle_start : int, optional
        Start of middle region for peak search (default: 500)
    middle_end : int, optional
        End of middle region for peak search (default: 3000)
    cross_size : int, optional
        Size of cross search area (default: 400)
    cross_width : int, optional
        Width of cross search bar (default: 20)

    Returns
    -------
    segments : list
        List of 16 image segments (4x4 grid)
    segment_info : list
        List of dictionaries with segment metadata
    cropped_image : ndarray
        The cropped and processed image
    grid_lines : dict
        Dictionary with 'x_grid' and 'y_grid' coordinates
    """
    
    # Step 0: Read image if it's a file path, otherwise keep the image object
    if isinstance(image, (str, os.PathLike)):
        image = io.imread(image)

    # Step 1: Detect and crop holder
    image = isolate_carrier(image, threshold=threshold,
                            max_object_size=max_object_size, rotate=rotate)

    # Step 3: Convert to grayscale (now on potentially rotated image)
    image_gray = color.rgb2gray(image)

    # Step 4: Find horizontal peaks (rows with samples)
    three_peaks, _ = find_horizontal_peaks(
        image_gray, bar_height=bar_height, bar_width=bar_width,
        peak_height=peak_height, peak_distance=peak_distance,
        middle_start=middle_start, middle_end=middle_end)

    # Step 5: Find cross positions at each y-position
    cross_coordinates = find_cross_peaks_at_y(
        image_gray, three_peaks, cross_size=cross_size, cross_width=cross_width,
        peak_height=peak_height, peak_distance=peak_distance)

    # Step 6: Calculate grid boundaries from cross positions
    if len(cross_coordinates) != 9:
        raise ValueError(
            f"Expected 9 cross coordinates (3 rows x 3 columns) but found "
            f"{len(cross_coordinates)}. Try adjusting peak_height or peak_distance."
        )

    y_sorted = sorted(cross_coordinates[:, 1])

    # Average positions for the 3x3 cross grid
    y_str = int(np.mean(y_sorted[:3]))
    y_mid = int(np.mean(y_sorted[3:6]))
    y_end = int(np.mean(y_sorted[6:9]))

    # Group crosses by row (3 per row, x already sorted within each row) and
    # discard rows whose column positions don't line up with the rest, since
    # a row can score as a horizontal peak (e.g. a printed label) without
    # actually containing crosses.
    rows_x = cross_coordinates[:, 0].reshape(3, 3)
    col_medians = np.median(rows_x, axis=0)
    spacing_scale = (col_medians[-1] - col_medians[0]) / 2
    row_ok = np.all(np.abs(rows_x - col_medians) < 0.3 * spacing_scale, axis=1)
    good_rows = rows_x[row_ok] if row_ok.any() else rows_x

    x_str, x_mid, x_end = (int(v) for v in good_rows.mean(axis=0))

    # Calculate spacing and extrapolate to 4x4 grid
    x_spacing = (x_end - x_str) / 2
    y_spacing = (y_end - y_str) / 2

    x_grid = [
        int(x_str - x_spacing),  # Left boundary
        x_str,                   # First cross column
        x_mid,                   # Middle cross column
        x_end,                   # Right cross column
        int(x_end + x_spacing)   # Right boundary
    ]

    y_grid = [
        int(y_str - y_spacing),  # Top boundary
        y_str,                   # First cross row
        y_mid,                   # Middle cross row
        y_end,                   # Bottom cross row
        int(y_end + y_spacing)   # Bottom boundary
    ]

    # Step 7: Extract 16 segments
    segments = dict()
    
    idx = 0
    for row in range(4):
        for col in range(4):
            
            well_idx = number_to_well(idx)
            segments[well_idx] = dict()
            
            # Define boundaries for this segment
            x_start = max(0, x_grid[col])
            x_end = min(image_gray.shape[1], x_grid[col + 1])
            y_start = max(0, y_grid[row])
            y_end = min(image_gray.shape[0], y_grid[row + 1])

            # Extract the segment
            segment = image[y_start:y_end, x_start:x_end]
            
            # Store data in dict
            segments[well_idx].update(
                {
                    "segment" : segment,
                    "carrier_well" : number_to_well(idx),
                    'row': row,
                    'col': col,
                    'x_range': (x_start, x_end),
                    'y_range': (y_start, y_end),
                    'shape': segment.shape,
                })
            idx += 1
            
    grid_lines = {'x_grid': x_grid, 'y_grid': y_grid}

    return segments, image, grid_lines
