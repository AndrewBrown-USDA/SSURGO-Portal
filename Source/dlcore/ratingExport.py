# ratingExport.py
# Export a generated rating table to CSV, tab-delimited text, JSON, Excel,
# or a shapefile of the map unit polygons joined to the rating.
# Files go to an "Exports" folder beside the database unless a save location
# is given. Shapefiles are refused if any part would reach the 2 GB limit.

import math
import os
import re
import threading
import uuid

from dlcore.dlutilities import DlUtilities
from template_logger import tlogger

SHAPEFILE_LIMIT_BYTES = 2 * 1024 ** 3
SHAPEFILE_PARTS = [".shp", ".shx", ".dbf", ".prj", ".cpg"]
FILE_EXTENSIONS = {
    "csv": ".csv",
    "txt": ".txt",
    "json": ".json",
    "xlsx": ".xlsx",
    "shp": ".shp",
    "tif": ".tif",
}
SPATIAL_TYPES = ("shp", "tif")
RASTER_NODATA = -9999.0
RASTER_BLOCK_CELLS = 20000000  # about 0.5 GB of working memory per block


class ExportCancelled(Exception):
    """Raised inside an export when the user cancels it."""


_exportJobs = {}
_exportJobsLock = threading.Lock()
BASE_COLUMNS = ["areasymbol", "areaname", "mukey", "musym", "muname"]
RATING_TABLE_PATTERN = re.compile(r"^rating_[A-Za-z0-9_]+$")


def _ratingColumns(connection, tablename):
    """Return (ratingColumn, pctColumn) for a generated rating table."""
    columns = [row[1] for row in connection.execute(f"PRAGMA table_info([{tablename}])")]
    pctColumns = [name for name in columns if name.startswith("pctMU_")]
    ratingColumns = [
        name for name in columns
        if name not in BASE_COLUMNS and not name.startswith("pctMU_")
    ]
    if len(ratingColumns) != 1 or len(pctColumns) != 1:
        raise ValueError(
            f"Table {tablename} does not have the expected rating and percent columns."
        )
    return ratingColumns[0], pctColumns[0]


def _tableExists(connection, tablename):
    cursor = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE name = ? AND type IN ('table', 'view')",
        (tablename,)
    )
    return cursor.fetchone() is not None


def _writeTable(database, tablename, filetype, outPath):
    import pandas as pd

    status, conn, errorMessage = DlUtilities.create_connection(database)
    if not status:
        raise Exception(errorMessage)
    try:
        frame = pd.read_sql_query(f"SELECT * FROM [{tablename}]", conn)
    finally:
        conn.close()

    # The percent column is whole numbers; keep it integer when nulls are present.
    for column in frame.columns:
        if column.startswith("pctMU_"):
            frame[column] = frame[column].astype("Int64")

    if filetype == "csv":
        frame.to_csv(outPath, index=False)
    elif filetype == "txt":
        frame.to_csv(outPath, index=False, sep="\t")
    elif filetype == "json":
        frame.to_json(outPath, orient="records", indent=2)
    elif filetype == "xlsx":
        frame.to_excel(outPath, index=False, sheet_name=tablename[:31])
    else:
        raise ValueError(f"Unsupported table file type: {filetype}")


def _removeShapefileParts(outPath):
    base = os.path.splitext(outPath)[0]
    for ext in SHAPEFILE_PARTS:
        if os.path.exists(base + ext):
            os.remove(base + ext)


def _writeShapefile(database, tablename, outPath):
    from osgeo import gdal

    status, conn, errorMessage = DlUtilities.create_connection(database)
    if not status:
        raise Exception(errorMessage)
    try:
        ratingColumn, pctColumn = _ratingColumns(conn, tablename)
    finally:
        conn.close()

    # Map unit polygons joined to the rating. The joined fields are renamed to
    # short names because shapefile field names are limited to 10 characters.
    sql = (
        f"SELECT m.*, r.[{ratingColumn}] AS rating, r.[{pctColumn}] AS pctmu "
        f"FROM mupolygon AS m LEFT JOIN [{tablename}] AS r "
        f"ON CAST(m.mukey AS INTEGER) = r.mukey"
    )

    _removeShapefileParts(outPath)
    result = gdal.VectorTranslate(
        outPath,
        database,
        format="ESRI Shapefile",
        SQLStatement=sql,
        SQLDialect="sqlite"
    )
    if result is None:
        raise Exception("GDAL could not write the shapefile.")
    result = None  # Release the GDAL dataset so the files are flushed.

    base = os.path.splitext(outPath)[0]
    for ext in SHAPEFILE_PARTS:
        partPath = base + ext
        if os.path.exists(partPath) and os.path.getsize(partPath) >= SHAPEFILE_LIMIT_BYTES:
            _removeShapefileParts(outPath)
            raise Exception(
                f"The shapefile is 2 GB or larger ({os.path.basename(partPath)}). "
                "Choose a different output format."
            )


class ZoneTooSmallError(Exception):
    """Raised when a map unit zone is smaller than the requested cell size, so it has no cells to write."""


def findMurasters(database):
    """
    Every map unit raster beside the database, one per map unit zone, as (path, label) pairs.
    Zone files are named muraster_<resolution>m<suffix>.tif, for example muraster_10m_Alaska.tif.
    CONUS (no suffix) comes first; the other zones follow in name order.
    """
    import glob
    zones = []
    for path in glob.glob(os.path.join(os.path.dirname(database), "muraster*.tif")):
        name = os.path.basename(path)
        match = re.match(r"^muraster_\d+m(.*)\.tif$", name, re.IGNORECASE)
        suffix = match.group(1) if match else os.path.splitext(name)[0][len("muraster"):]
        label = " ".join(part for part in suffix.strip("_").split("_") if part)
        zones.append((path, label))
    zones.sort(key=lambda zone: (zone[1] != "", zone[1].casefold(), zone[0]))
    return zones


def _findMuraster(database):
    """Return the map unit raster beside the database (the same file the layer files use), or None."""
    import glob
    matches = sorted(glob.glob(os.path.join(os.path.dirname(database), "muraster*.tif")))
    return matches[0] if matches else None


def _writeRaster(database, tablename, outPath, cellSize=None, progress=None, isCancelled=None, muraster=None):
    """
    Write a GeoTIFF of the rating: each cell holds the final rating of its map unit.
    Numeric ratings are stored as values. Text ratings are stored as integer codes,
    with a raster attribute table that maps each code to its text (0 = no rating).
    The map unit raster sets the layout. If cellSize is given, it is resampled to that
    size with nearest-neighbour so map unit IDs are not blended.
    The raster is processed in blocks of rows, so a whole-state raster does not need
    to fit in memory.
    """
    import numpy as np
    from osgeo import gdal, osr

    muraster = muraster or _findMuraster(database)
    if muraster is None:
        raise Exception("No muraster TIFF was found beside the database, so a raster can't be created.")

    status, conn, errorMessage = DlUtilities.create_connection(database)
    if not status:
        raise Exception(errorMessage)
    try:
        ratingColumn, _ = _ratingColumns(conn, tablename)
        rows = conn.execute(f"SELECT mukey, [{ratingColumn}] FROM [{tablename}]").fetchall()
    finally:
        conn.close()

    keys = []
    rawRatings = []
    for mukey, rating in rows:
        if rating is None or mukey is None:
            continue
        keys.append(int(mukey))
        rawRatings.append(rating)
    if len(keys) == 0:
        raise Exception(f"{tablename} has no rating values to write to a raster.")

    # Numeric ratings are stored as their values. Text ratings are stored as integer
    # codes, with the text kept in the raster's attribute table (like the ArcGIS Lookup tool).
    isText = False
    numbers = []
    for rating in rawRatings:
        try:
            numbers.append(float(rating))
        except (TypeError, ValueError):
            isText = True
            break

    keys = np.asarray(keys, dtype=np.int64)
    order = np.argsort(keys)
    keys = keys[order]
    if isText:
        texts = [str(rating) for rating in rawRatings]
        labels = sorted(set(texts))
        codes = {label: index + 1 for index, label in enumerate(labels)}
        values = np.asarray([codes[texts[i]] for i in order], dtype=np.int32)
        noDataValue = 0
        blockDtype = np.int32
        gdalType = gdal.GDT_Int32
    else:
        values = np.asarray([numbers[i] for i in order], dtype=np.float32)
        noDataValue = RASTER_NODATA
        blockDtype = np.float32
        gdalType = gdal.GDT_Float32

    source = gdal.Open(muraster)
    if source is None:
        raise Exception(f"GDAL could not open {muraster}.")

    resampled = None
    tempPath = None
    rasterOut = None
    outBand = None
    try:
        if cellSize:
            # Resample to a temporary file on disk, not memory, so large areas fit.
            tempPath = outPath + ".resampling.tif"
            # The cell size is in metres. Zones in geographic coordinates (for example the Pacific
            # territories, in degrees) need it converted, or GDAL reads 1000 as 1000 degrees.
            xRes, yRes = cellSize, cellSize
            sourceGt = source.GetGeoTransform()
            sourceSrs = osr.SpatialReference(wkt=source.GetProjection())
            if sourceSrs.IsGeographic():
                centreLat = sourceGt[3] + sourceGt[5] * source.RasterYSize / 2
                yRes = cellSize / 111320.0
                xRes = cellSize / (111320.0 * max(0.01, math.cos(math.radians(centreLat))))
            # A zone narrower or shorter than one cell has no cells to write. Check before GDAL fails on it.
            if abs(sourceGt[1]) * source.RasterXSize / xRes < 1 or abs(sourceGt[5]) * source.RasterYSize / yRes < 1:
                raise ZoneTooSmallError(
                    f"This zone is smaller than the requested cell size of {cellSize:g}, so it has no cells to write."
                )
            gdal.ErrorReset()
            resampled = gdal.Warp(tempPath, source, xRes=xRes, yRes=yRes, resampleAlg="near", format="GTiff")
            if resampled is not None and (resampled.RasterXSize == 0 or resampled.RasterYSize == 0):
                raise ZoneTooSmallError(
                    f"This zone is smaller than the requested cell size of {cellSize:g}, so it has no cells to write."
                )
            if resampled is None:
                gdalMessage = gdal.GetLastErrorMsg().strip()
                raise Exception(
                    f"GDAL could not resample the map unit raster to the requested cell size of {cellSize:g}. "
                    f"{gdalMessage}".strip()
                )
            grid = resampled
        else:
            grid = source

        band = grid.GetRasterBand(1)
        width = grid.RasterXSize
        height = grid.RasterYSize

        driver = gdal.GetDriverByName("GTiff")
        rasterOut = driver.Create(
            outPath, width, height, 1, gdalType,
            ["TILED=YES", "COMPRESS=DEFLATE", "BIGTIFF=IF_SAFER"]
        )
        rasterOut.SetGeoTransform(grid.GetGeoTransform())
        rasterOut.SetProjection(grid.GetProjection())
        outBand = rasterOut.GetRasterBand(1)
        outBand.SetNoDataValue(noDataValue)

        # Rows per block are chosen so each block holds about RASTER_BLOCK_CELLS cells.
        rowsPerBlock = max(1, min(height, RASTER_BLOCK_CELLS // max(1, width)))
        for yoff in range(0, height, rowsPerBlock):
            if isCancelled and isCancelled():
                raise ExportCancelled("Export cancelled.")
            blockRows = min(rowsPerBlock, height - yoff)
            # Read IDs as 32-bit unsigned (the muraster type) and widen only one block at a time.
            mukeys = band.ReadAsArray(0, yoff, width, blockRows).astype(np.int64)
            positions = np.clip(np.searchsorted(keys, mukeys), 0, len(keys) - 1)
            found = keys[positions] == mukeys
            block = np.full(mukeys.shape, noDataValue, dtype=blockDtype)
            block[found] = values[positions[found]]
            outBand.WriteArray(block, 0, yoff)
            if progress:
                progress((yoff + blockRows) / height)

        if isText:
            attributeTable = gdal.RasterAttributeTable()
            attributeTable.CreateColumn("Value", gdal.GFT_Integer, gdal.GFU_MinMax)
            attributeTable.CreateColumn("Rating", gdal.GFT_String, gdal.GFU_Name)
            attributeTable.SetRowCount(len(labels))
            for row, label in enumerate(labels):
                attributeTable.SetValueAsInt(row, 0, codes[label])
                attributeTable.SetValueAsString(row, 1, label)
            outBand.SetDefaultRAT(attributeTable)

        # Overviews are reduced-resolution copies. QGIS and ArcGIS use them to draw
        # zoomed-out views quickly; without them a large raster is slow to draw.
        # NEAREST keeps the rating codes and values unchanged.
        overviewLevels = []
        level = 2
        while min(width, height) // level >= 256:
            overviewLevels.append(level)
            level *= 2
        if overviewLevels:
            rasterOut.BuildOverviews("NEAREST", overviewLevels)
        outBand.FlushCache()
        rasterOut = None
        tlogger.info(
            f"Raster written: {outPath} ({width} x {height} cells, "
            f"cell size {grid.GetGeoTransform()[1]})"
        )
    finally:
        # Drop GDAL references so the output file is closed (needed to delete it after a cancel).
        outBand = None
        rasterOut = None
        band = None
        grid = None
        resampled = None
        source = None
        if tempPath and os.path.exists(tempPath):
            os.remove(tempPath)

def _safeBaseName(text):
    """A rating name made safe for file names (Windows does not allow \ / : * ? " < > |)."""
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", str(text or "")).strip().rstrip(".")
    return cleaned or None


def inputCellSize(database):
    """The cell size of the map unit raster beside the database, or None."""
    from osgeo import gdal
    muraster = _findMuraster(database)
    if muraster is None:
        return None
    dataset = gdal.Open(muraster)
    if dataset is None:
        return None
    return round(abs(dataset.GetGeoTransform()[1]), 4)


def _outputFileName(ratingName, tablename, filetype, database, cellSize, regionLabel=""):
    """
    File name for an export, based on the full rating name, for example
    "Brush Management (314) - Dominant Condition - Raster_10m.tif".
    Falls back to the table name if no rating name was given.
    """
    baseName = _safeBaseName(ratingName) or tablename
    if filetype == "tif":
        size = cellSize if cellSize else inputCellSize(database)
        region = f" - {regionLabel}" if regionLabel else ""
        if size:
            return f"{baseName} - Raster_{size:g}m{region}.tif"
        return f"{baseName} - Raster{region}.tif"
    if filetype == "shp":
        return f"{baseName} - Vector.shp"
    return f"{baseName} - Table{FILE_EXTENSIONS[filetype]}"


def exportRatingTable(request, progress=None, isCancelled=None):
    """Handle an 'exportratingresults' request. Returns the saved file path on success."""
    database = request["database"]
    tablename = request["tablename"]
    filetype = str(request["filetype"]).strip().lower()
    savelocation = (request.get("savelocation") or "").strip()

    if filetype not in FILE_EXTENSIONS:
        return {
            "status": False,
            "message": "Unsupported export type",
            "errormessage": f"File type '{filetype}' is not supported."
        }
    if not RATING_TABLE_PATTERN.match(tablename):
        return {
            "status": False,
            "message": "Invalid rating table",
            "errormessage": f"'{tablename}' is not a rating table name."
        }
    if not os.path.isfile(database):
        return {
            "status": False,
            "message": "Database not found",
            "errormessage": f"Database {database} was not found."
        }

    status, conn, errorMessage = DlUtilities.create_connection(database)
    if not status:
        return {"status": False, "message": "Unable to connect to database", "errormessage": errorMessage}
    try:
        tableFound = _tableExists(conn, tablename)
    finally:
        conn.close()
    if not tableFound:
        return {
            "status": False,
            "message": "Rating table not found",
            "errormessage": f"Table {tablename} does not exist in the database."
        }

    # Cell size is optional for rasters. Blank or zero means the input raster's size.
    cellSize = request.get("cellsize")
    if cellSize in (None, "", 0):
        cellSize = None
    else:
        try:
            cellSize = float(cellSize)
        except (TypeError, ValueError):
            cellSize = None
        if cellSize is None or cellSize <= 0:
            return {
                "status": False,
                "message": "Invalid cell size",
                "errormessage": "The cell size must be a positive number."
            }

    # Tabular files and spatial files (shapefile and raster) are kept in separate folders.
    categoryFolder = "Spatial" if filetype in SPATIAL_TYPES else "Tabular"
    exportFolder = savelocation or os.path.join(os.path.dirname(database), "Exports")
    exportFolder = os.path.join(exportFolder, categoryFolder)
    os.makedirs(exportFolder, exist_ok=True)
    # Rasters are written once per map unit zone (CONUS, Alaska, Hawaii, Mexico, territories).
    # Other file types are written once.
    zones = (findMurasters(database) or [(None, "")]) if filetype == "tif" else [(None, "")]
    outPaths = [
        os.path.join(exportFolder, _outputFileName(request.get("ratingname"), tablename, filetype, database, cellSize, zoneLabel))
        for zonePath, zoneLabel in zones
    ]
    written = []
    skipped = []
    try:
        for index, (zonePath, zoneLabel) in enumerate(zones):
            outPath = outPaths[index]
            if filetype == "shp":
                _writeShapefile(database, tablename, outPath)
            elif filetype == "tif":
                zoneProgress = None
                if progress:
                    def zoneProgress(fraction, index=index):
                        progress((index + fraction) / len(zones))
                try:
                    _writeRaster(database, tablename, outPath, cellSize, zoneProgress, isCancelled, zonePath)
                except ZoneTooSmallError as zoneError:
                    # Other zones still get their rasters; this one is reported to the user.
                    skipped.append(f"{zoneLabel or 'CONUS'}: {zoneError}")
                    continue
            else:
                _writeTable(database, tablename, filetype, outPath)
            written.append(outPath)
    except ExportCancelled:
        # Remove the partial file and any zone files already written by this export.
        for outPath in outPaths:
            if os.path.exists(outPath):
                os.remove(outPath)
        tlogger.info(f"Export of {tablename} to {filetype} was cancelled.")
        return {"status": False, "cancelled": True, "message": "Export cancelled", "errormessage": "The export was cancelled."}
    except Exception as ex:
        tlogger.error(f"Export of {tablename} to {filetype} failed: {ex}")
        return {"status": False, "message": "Export failed", "errormessage": str(ex)}

    if not written:
        return {"status": False, "message": "No raster created", "errormessage": "; ".join(skipped)}

    tlogger.info(f"Exported {tablename} to {', '.join(written)}")
    message = f"{filetype.upper()} file created" if len(written) == 1 else f"{len(written)} {filetype.upper()} files created"
    if skipped:
        message = message + ". Not created: " + "; ".join(skipped)
    return {
        "status": True,
        "message": message,
        "savelocation": written[0],
        "savelocations": written
    }

# Background export jobs. One job creates every selected file type, reports progress, and can be
# cancelled. Cancelling stops the job and deletes all of the files it created.
def startExportJob(request):
    """Start the selected exports in a background thread and return the job id."""
    fileTypes = request.get("filetypes") or [request.get("filetype")]
    fileTypes = [str(fileType).strip().lower() for fileType in fileTypes if fileType]
    if not fileTypes or any(fileType not in FILE_EXTENSIONS for fileType in fileTypes):
        return {"status": False, "message": "Unsupported export type", "errormessage": "Choose one or more supported file types."}
    jobId = uuid.uuid4().hex
    job = {
        "status": "running", "fraction": 0.0, "current": fileTypes[0], "results": [],
        "outputs": [], "cancel": threading.Event(),
    }
    with _exportJobsLock:
        _exportJobs[jobId] = job

    def runJob():
        count = len(fileTypes)
        try:
            for index, fileType in enumerate(fileTypes):
                if job["cancel"].is_set():
                    break
                job["current"] = fileType

                def progress(fraction, index=index):
                    job["fraction"] = (index + fraction) / count

                fileRequest = dict(request, filetype=fileType)
                result = exportRatingTable(fileRequest, progress=progress, isCancelled=job["cancel"].is_set)
                job["results"].append(dict(result, filetype=fileType))
                if result.get("status"):
                    job["outputs"].extend(result.get("savelocations", []))
                if result.get("cancelled"):
                    break
                job["fraction"] = (index + 1) / count

            if job["cancel"].is_set():
                for outputPath in job["outputs"]:
                    if os.path.exists(outputPath):
                        os.remove(outputPath)
                job["status"] = "cancelled"
            elif all(result.get("status") for result in job["results"]) and len(job["results"]) == count:
                job["status"] = "done"
            else:
                job["status"] = "failed"
        except Exception as ex:
            job["results"].append({"status": False, "message": "Export failed", "errormessage": str(ex)})
            job["status"] = "failed"

    threading.Thread(target=runJob, daemon=True).start()
    return {"status": True, "message": "Export started", "jobid": jobId}


def exportJobProgress(request):
    """Report a job's status and progress. Finished jobs are returned once, then forgotten."""
    jobId = request.get("jobid")
    with _exportJobsLock:
        job = _exportJobs.get(jobId)
        if job is None:
            return {"status": False, "message": "Unknown export job", "errormessage": "The export job was not found."}
        if job["status"] != "running":
            del _exportJobs[jobId]
    response = {
        "status": True, "message": job["status"], "jobstatus": job["status"],
        "fraction": job["fraction"], "current": job["current"],
    }
    if job["status"] != "running":
        response["results"] = job["results"]
    return response


def cancelExportJob(request):
    """Ask a running export job to stop. It stops at the next checkpoint and deletes its files."""
    jobId = request.get("jobid")
    with _exportJobsLock:
        job = _exportJobs.get(jobId)
    if job is None:
        return {"status": False, "message": "Unknown export job", "errormessage": "The export job was not found."}
    job["cancel"].set()
    return {"status": True, "message": "Cancelling"}
