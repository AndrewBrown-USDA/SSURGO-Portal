# SSURGODownloader.py

# Allow a conditional import test, this will only throw
# an execption if environment has not been initialized.
# Developer note: we have to do this to allow the import of X06.
import sys
import os
import traceback
import urllib
import shutil
import zipfile
import socket
import json
import io
import logging
from datetime import datetime
from time import sleep, time
from urllib.request import URLError, HTTPError, urlopen, urlretrieve
import multiprocessing as mp
import concurrent.futures as cf
import itertools as it
import config
from template_logger import tlogger
try:
    import requests
except:
    pass


class BulkDownloader:

    def __init__(self, request: str) -> None:
        #self.data = json.loads(request)
        self.outputFolder = request["downloaddir"]
        self.surveyList = request["soilsurveyareas"]
        self.overwriteFlg = request["overwriteflg"] if "overwriteflg" in request else False
        self.usercutoff = request["creationcutoff"] if "creationcutoff" in request else None
        self.formattedSSAList = []
        self.paramSet = []
        self.surveyCount = 0
        self.serverError = False

        """
        Adapted from https://github.com/alexwlchan/concurrently/blob/main/concurrently.py

        Generates (input, output) tuples as the calls to ``fn`` complete.

        See https://alexwlchan.net/2019/10/adventures-with-concurrent-futures/ for an explanation
        of how this function works.

        Parameters
        ----------
        fn : function
            The function that it to be run in parallel.
        max_concurrency : int
            Maximum number of processes, parameter for itertools islice function.
        iterSets : list
            List of dictionaries that will be iterated through. The keys of the dictionary
            must be the same for each dictionary and align with keywords of the function.
        constSets : dict
            Dictionary of parameters that constant for each iteration of the function
            ``fn``. Dictionary keys must align with function keywords.
        """
    def concurrently(self, fn, max_concurrency): #, iterSets, constSets ):
        try:
            # Make sure we get a consistent iterator throughout, rather than
            # getting the first element repeatedly.
            fn_inputs = iter(self.paramSet)

            with cf.ThreadPoolExecutor() as executor:
                # initialize first set of processes
                futures = {
                    executor.submit(fn, **params): params
                    for params in it.islice(fn_inputs, max_concurrency)
                }
                # Wait for a future to complete, returns sets of complete and incomplete futures
                while futures:
                    done, _ = cf.wait(
                        futures, return_when = cf.FIRST_COMPLETED
                    )

                    for fut in done:
                        # once process is done clear it out, yield results and params
                        original_input = futures.pop(fut)
                        yield original_input, fut.result()

                    # Sends another set of processes equivalent in size to those just completed
                    # to executor to keep it at max_concurrency in the pool at a time,
                    # to keep memory consumption down.
                    futures.update({executor.submit(fn, **params): params
                    for params in it.islice(fn_inputs, len(done))
                    })

        except GeneratorExit:
            print('error2')
        except Exception as ex:
            print(f'error3: {ex}')

    @staticmethod
    def check_for_sapolygons():
        """Add missing soil-survey area names to the local sapoly GeoJSON.

        The polygon download remains suspended. The existing sapoly.geojson is
        enriched in place with AREANAME values retrieved from Soil Data Access.
        This provides the ``areaname`` property expected by the downloader map.

        Returns
        -------
        bool
            True when the file already contained area names or was updated
            successfully; otherwise False.
        """
        # The packaged application keeps sapoly.geojson beside the .pyz. When
        # running from extracted source, the file is under resources.
        if config.isPyzFile:
            file_path = os.path.join(os.path.dirname(sys.argv[0]), 'sapoly.geojson')
        else:
            file_path = os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                'resources',
                'sapoly.geojson'
            )

        if not os.path.isfile(file_path):
            tlogger.warning(
                f"sapoly.geojson was not found at {file_path}; "
                "the suspended polygon download was not started."
            )
            return False

        try:
            with open(file_path, 'r', encoding='utf-8-sig') as file:
                ssa_data = json.load(file)

            features = ssa_data.get('features', [])
            if not features:
                tlogger.warning(f"No features were found in {file_path}")
                return False

            # Collect area symbols whose polygons do not already contain a name.
            missing_symbols = set()
            for feature in features:
                properties = feature.get('properties') or {}
                area_symbol = (
                    properties.get('areasymbol')
                    or properties.get('AREASYMBOL')
                    or properties.get('AreaSymbol')
                )
                area_name = (
                    properties.get('areaname')
                    or properties.get('AREANAME')
                    or properties.get('AreaName')
                )
                if area_symbol and not area_name:
                    missing_symbols.add(str(area_symbol).strip().upper())

            if not missing_symbols:
                tlogger.info("sapoly.geojson already contains soil survey area names.")
                return True

            url = config.get('sdaPostRestUrl')
            area_names = {}
            symbols = sorted(missing_symbols)
            chunk_size = 500

            # Query in chunks so the SQL request remains manageable.
            for offset in range(0, len(symbols), chunk_size):
                chunk = symbols[offset:offset + chunk_size]
                quoted_symbols = ','.join(
                    "'{}'".format(symbol.replace("'", "''"))
                    for symbol in chunk
                )
                query = (
                    "SELECT AREASYMBOL, AREANAME "
                    "FROM SASTATUSMAP "
                    f"WHERE AREASYMBOL IN ({quoted_symbols})"
                )
                request = {
                    'format': 'JSON',
                    'query': query,
                }
                request_data = json.dumps(request).encode('ascii')

                with urllib.request.urlopen(url, request_data, timeout=30) as response:
                    result = json.loads(response.read().decode('utf-8'))

                for row in result.get('Table', []):
                    if not isinstance(row, (list, tuple)) or len(row) < 2:
                        continue
                    area_symbol, area_name = row[0], row[1]
                    if area_symbol and area_name:
                        area_names[str(area_symbol).strip().upper()] = str(area_name).strip()

            updated_count = 0
            for feature in features:
                properties = feature.setdefault('properties', {})
                area_symbol = (
                    properties.get('areasymbol')
                    or properties.get('AREASYMBOL')
                    or properties.get('AreaSymbol')
                )
                if not area_symbol:
                    continue

                area_name = area_names.get(str(area_symbol).strip().upper())
                if area_name:
                    # The map uses lowercase GeoJSON property names. Keep any
                    # existing differently-cased property, but always provide
                    # the lowercase key expected by the UI.
                    if properties.get('areaname') != area_name:
                        properties['areaname'] = area_name
                        updated_count += 1

            if updated_count == 0:
                tlogger.warning(
                    "Soil Data Access returned no matching area names for "
                    f"{len(missing_symbols)} polygon(s)."
                )
                return False

            # Write atomically so an interrupted write cannot corrupt the map.
            temp_path = file_path + '.tmp'
            with open(temp_path, 'w', encoding='utf-8') as file:
                json.dump(ssa_data, file, ensure_ascii=False, separators=(',', ':'))
            os.replace(temp_path, file_path)

            unresolved = len(missing_symbols) - len(area_names)
            tlogger.info(
                f"Added area names to {updated_count} sapoly.geojson feature(s); "
                f"{max(unresolved, 0)} area symbol(s) were unresolved."
            )
            return True

        except (HTTPError, URLError, socket.timeout) as error:
            tlogger.error(f"Unable to retrieve soil survey area names from SDA: {error}")
            return False
        except (OSError, ValueError, json.JSONDecodeError) as error:
            tlogger.error(f"Unable to update {file_path}: {error}")
            return False
        except Exception as error:
            tlogger.error(f"Unexpected error while adding area names to sapoly.geojson: {error}")
            return False

    @staticmethod
    def download_sapoly_file(file_path: str):
        """Download the sapoly.geojson file from WSS."""
        try:
            tlogger.info(f"Downloading sapoly.geojson from {config.get('sapolyDownloadUrl')} to {file_path}")
            print("Downloading new sapoly.geojson file")
            urlretrieve(config.get("sapolyDownloadUrl"), file_path)
            tlogger.info(f"Finished downloading sapoly.geojson")
            print(f"Finished downloading sapoly.geojson to {file_path}")
        except Exception as e:
            tlogger.error(f"Failed to download the sapoly.geojson file from {config.get('sapolyDownloadUrl')}: {e}")
            print("An error occured trying to download the sapoly.geojson file")
    ## ===================================================================================
    #function call in ProcessSurvey is currently commented out, so this is not used.
    #TODO: If we keep functionality of only older existing datasets being overwritten, this method needs to be resurrected
    def CheckExistingDataset(self, areaSym, surveyDate, newFolder):
        """Checks if a most current and complete download of the survey exist

        Parameters
        ----------
        areaSym : str
            The area symbol of current soil survey area being processed.
        surveyDate : str
            The date the soil survey area was updated on WSS.
        newFolder : str
            Path of the soil survey download.
        newDB : str
            Path for the soil survey Template, None if option not selected.

        Returns
        -------
        bool
            DESCRIPTION.

        """
        try:
            # file count per SSRUGO version 2.3.3
            mainN = 5 # template database may not have been requested and is not needed
            spatN = 26
            tabN = 68
            spatF = os.path.join(newFolder, 'spatial')
            tabF = os.path.join(newFolder, 'tabular')
            saCatalog = os.path.join(tabF, "sacatlog.txt")

            dbDate = 0
            surveyDate = surveyDate.replace('-', '')

            # Check folders for completeness
            if len(os.listdir(newFolder)) >= mainN:
                if os.path.isdir(spatF) and len(os.listdir(spatF)) >= spatN:
                    if os.path.isdir(tabF) and len(os.listdir(tabF)) >= tabN:
                        if os.path.isfile(saCatalog):
                            fh = open(saCatalog, "r")
                            rec = fh.readline()
                            fh.close()
                            # Example date (which is index 3 in pipe-delimited file):  9/23/2014 6:49:27
                            vals = rec.split("|")
                            recDate = vals[3]
                            wssDate = "%m/%d/%Y %H:%M:%S"  # string date format used for SAVEREST in text file
                            intDate = "%Y%m%d"             # YYYYMMDD format for comparison
                            dateObj = datetime.strptime(recDate, wssDate)
                            dbDate = int(dateObj.strftime(intDate))

                            if surveyDate <= dbDate:
                                # download_b = False
                                msgs = f"\nLocal dataset for {areaSym} already exists (date of {dbDate})"
                                return (1, msgs)
            # Current version is incomplete, remove and flag to download
            shutil.rmtree(newFolder, True)
            if os.path.isdir(newFolder):
                try:
                    shutil.rmtree(newFolder)
                except PermissionError as e:
                    msgs = f"Failed to delete obsolete dataset ({newFolder})"
                    msgs = msgs + f'\nPermission Error: {e}'
                    return [1, msgs]
            else:
                return (True, surveyDate)
            if os.path.isdir(newFolder):
                msgs = f"Failed to delete obsolete dataset ({newFolder})"
                return (1, msgs)
            else:
                return (0, surveyDate)

        except:
            func = sys._getframe(  ).f_code.co_name
            msgs = pyErr(func)
            return [2, msgs]

    ## ===================================================================================
    def GetDownload(self, areaSym, surveyDate):
        """Download and unzip a survey from Web Soil Survey.
        Parameters
        ----------
        areasym : str
            The area symbol of current soil survey area being processed.
        surveyDate : str
            The survey date in YYYYMMDD format.

        Returns
        -------
        list : [status_code, message]
            status_code: 0 success, 1 validation/unzip failure, 2 network/server error
            message: optional human-readable message
        """
        baseURL = config.get("wssDownloadUrl")

        try:
            # Construct filename and URL
            zipName = f"wss_SSA_{areaSym}_[{surveyDate}].zip"
            zipURL = baseURL + zipName
            tlogger.info(f"Downloading survey {areaSym} from Web Soil Survey: {zipURL}")
            print(f"\tDownloading survey {areaSym} from Web Soil Survey...")

            # Perform download
            r = requests.get(zipURL, timeout=60)
            r.raise_for_status()

            # Wrap in BytesIO for in-memory zip handling
            bio = io.BytesIO(r.content)

            # Quick sanity check: did we get a real zip?
            if not zipfile.is_zipfile(bio):
                # Often indicates a maintenance HTML page instead of a ZIP
                msg = f"Download returned non-ZIP content for {areaSym} ({zipURL})"
                tlogger.warning(msg)
                return [1, msg]

            bio.seek(0)
            with zipfile.ZipFile(bio) as z:
                # Integrity test before extraction
                bad = z.testzip()
                if bad:
                    msg = f"Corrupted zip for {areaSym}: first bad file {bad} ({zipURL})"
                    tlogger.warning(msg)
                    return [1, msg]

                # Extract contents
                z.extractall(path=self.outputFolder)

            # ------------------------------
            # FINAL VALIDATION STEP (NEW)
            # ------------------------------
            expected_prefixes = [
                areaSym.upper(),
                f"wss_SSA_{areaSym}_[{surveyDate}]",
                f"soil_{areaSym.lower()}",
            ]

            unzipped_ok = False
            try:
                for item in os.listdir(self.outputFolder):
                    for prefix in expected_prefixes:
                        if item.lower().startswith(prefix.lower()):
                            unzipped_ok = True
                            break
                    if unzipped_ok:
                        break
            except Exception as e:
                # If listing fails, treat as unzip/validation failure
                msg = f"Validation error after unzip for {areaSym}: {e}"
                tlogger.warning(msg)
                return [1, msg]

            if not unzipped_ok:
                msg = f"Zip downloaded but did NOT unzip into expected folder structure for {areaSym}"
                tlogger.warning(msg)
                return [1, msg]

            return [0, None]

        except requests.HTTPError as e:
            msgs = f'HTTP Error {e}'
            return [2, msgs]

        except requests.Timeout:
            msgs = 'Soil Data Access timeout error'
            return [2, msgs]

        except socket.error as e:
            msgs = f'Socket error: {e}'
            msgs = msgs + '\nAlso possible File Explorer needs tob be closed'
            return [2, msgs]

        except socket.timeout as e:
            msgs = f'Socket timeout error: {e}'
            return [2, msgs]

        except URLError as e:
            msgs = f'URL error: {e}'
            msgs = msgs + f"\n{zipURL}"
            return [2, msgs]

        except HTTPError as e:
            msgs = f'HTTP error: {e}'
            msgs = msgs + f"\n{zipURL}"
            return [2, msgs]

        except zipfile.BadZipFile as e:
            msgs = f"Bad zip file: {e}\n{zipURL}"
            return [2, msgs]

        # Backward compatibility (older name)
        except zipfile.BadZipfile:
            msgs = "Bad zip file?\n" + f"{zipURL}"
            return [2, msgs]

        except Exception as e:
            func = sys._getframe().f_code.co_name
            tlogger.error(f"Unexpected error in {func} for {areaSym}: {e}")
            print("{}, {}".format(func, e))
            return [2, str(e)]

    ## ===================================================================================
    #TODO: implement overwrite functionality
    #def ProcessSurvey(self, outputFolder, areaSym, surveyInfo, overwriteFlg):
    def ProcessSurvey(self, areaSym, surveyInfo):
        """Manages the download process for each soil survey

        Parameters
        ----------
        areaSym : str
            The area symbol of current soil survey area being processed.
        surveyInfo : list
            The date the soil survey area was updated on WSS and survey name

        Returns
        -------
        str
            keywords: 'Successful', 'Skipped',or 'Failed'.
        """
        # Download and import the specified SSURGO dataset

        try:
            # get date string
            surveyDate = surveyInfo[0].strip()
            if not surveyDate:
                msgs = "No Survey Date in WSS SSA label"
                return [1, msgs]

            # Respect overwrite flag
            if self.overwriteFlg is False:
                existing_path = os.path.join(self.outputFolder, areaSym)
                if os.path.isdir(existing_path):
                    msgs = 'Will not overwrite ' + areaSym
                    return [0, msgs]

            # ---- Unified retry for download/unzip failures (NEW)
            MAX_RETRIES = 3  # unified retry attempts
            attempt = 1
            last_msg = None

            while attempt <= MAX_RETRIES:
                dcue, msg = self.GetDownload(areaSym, surveyDate)
                if dcue == 0:
                    # Success
                    return [0, '\tSurvey successfully downloaded']

                # Failure: either network/server error or unzip/validation failure
                last_msg = msg
                tlogger.warning(f"{areaSym} attempt {attempt} failed: {msg}")
                print(f"\tRetrying {areaSym} due to download/unzip failure: {msg}")

                # Exponential backoff before next attempt (seconds)
                if attempt < MAX_RETRIES:
                    retry_delay = 0.5 * (2 ** (attempt - 1))
                    sleep(retry_delay)
                attempt += 1

            # After retries, still failed
            return [dcue, last_msg]

        except Exception as e:
            tlogger.error(f"ProcessSurvey failed for {areaSym}: {e}")
            return [2, str(e)]

    def getSSAString(self):
        sQuery = """
            SELECT AREASYMBOL, AREANAME, CONVERT(varchar(10), [SAVEREST], 126) AS SAVEREST
            FROM SASTATUSMAP
            WHERE AREASYMBOL IN ({})
            ORDER BY AREASYMBOL
        """.format(','.join(f"'{itm}'" for itm in self.surveyList))
        print(sQuery)
        url = config.get('sdaPostRestUrl')

        # Create request using JSON, return data as JSON
        dRequest = dict()
        dRequest["format"] = "JSON"
        dRequest["query"] = sQuery
        jData = json.dumps(dRequest)

        # Send request to SDA Tabular service using urllib2 library
        #The except blocks don't work. I tried using the tool when the server was down for maintenance (302 error) and it
        #still always fell through to 'REST access successful'
        #Refer to stackoverflow.com/questions/24518944/try-except-when-using-python-requests-module if I try this again.
        #The most promising solution is still raise_for_status(), even though it didn't initially work for me.
        jData = jData.encode('ascii')

        #TODO: nested try can be avoid and all exceptions (jsondecodeerror, httperror, urlerror) can be wrapped one exception blocked
        #Also, error messages need to be print to logs.
        try:
            response = urllib.request.urlopen(url,jData,timeout=10)
            try:
                jsonString = response.read()
                what = json.loads(jsonString)
            except json.decoder.JSONDecodeError as error:
                print('JSON error ' + error.msg)
                # self.serverError = True
        except HTTPError as error:
            print('Data not retrieved because ' + error) #.strerror)
            print(dRequest["query"])
            self.serverError = True
        except URLError as error:
            if isinstance(error.reason, socket.timeout):
                QgsMessageLog.logMessage('Socket timed out. ' + error.strerror)
                self.serverError = True
            else:
                QgsMessageLog.logMessage('Unknown server error')
                self.serverError = True
        else:
            pass #self.logger.info('REST access successful')

        if self.serverError == False:
            # Convert the returned JSON string into a Python dictionary.
            data = json.loads(jsonString)
            del jsonString, jData, response

            # Iterate through dataList and reformat the data to create the menu choicelist
            for rec in data["Table"]:
                areasym, areaname, date = rec

                #Currently all areasymbols are in the format of 2 letters followed by 3 numbers except MXNL001
                #Instead of hard coding this one exception, I am keeping track of exception(s) with this list.
                #Note that I make no attempt to capture possible exceptions < 5 chars.
                if len(areasym) > 5:
                    self.overFive.append(areasym)

                if not date is None:
                    date = date.split(" ")[0]

                else:
                    date = "None"

                self.formattedSSAList.append(areasym + ",  " + str(date) + ",  " + areaname)

    def bulkDownload(self):
        # Use case 6a request: bulkDownload
        # Use case 6: "Download one or more SSAs into a containing folder that I specify."
        # Use "<script> ?bulkDownload" to retrieve schemas with request and response fields.
        #=> ['CA642,  2023-09-11,  Stanislaus County, California, Western Part',...]
        self.getSSAString()

        try:
            print(f"\n{len(self.formattedSSAList)} soil survey(s) selected for Web Soil Survey download")

            # ---- Prime For-loop
            # Create ordered list by Areasymbol
            # AREASYMBOL: Date, Survey Name, State
            # EX: CA101, 2023-09-06, Sutter County, California
            self.paramSet = [{'areaSym': s.split(',')[0].strip().upper(),
                    'surveyInfo': s.split(',')[1:]}
                    for s in self.formattedSSAList
                    if s.split(',')[0].strip().upper() != 'HT600']
            self.surveyCount = len(self.paramSet)
            threadCount = min(mp.cpu_count(), self.surveyCount)
            print(f"\tRunning on {threadCount} threads.\n")
            successCount = 0
            failList = []
            # Run import process
            for paramBack, output in self.concurrently(self.ProcessSurvey, threadCount):
                try:
                    outcome, msg = output
                    if outcome == 0:
                        print(f"{paramBack['areaSym']}:\t\n{msg}")
                        successCount += 1
                    elif outcome == 1:
                        print(f"{paramBack['areaSym']}:\t\n{msg}")
                        failList.append(paramBack['areaSym'])
                    else:
                        print(f"{paramBack['areaSym']}:\t\n{msg}")
                        failList.append(paramBack['areaSym'])
                except GeneratorExit:
                    print('error')
                    pass

            print("Processing complete...")
            print(f"\nSuccessfully downloaded {successCount} of {self.surveyCount} surveys.")
            if failList:
                print(f"\n{len(failList)} surveys failed to load:")
                for ssa in failList:
                    print(f"\t{ssa}")
                response = {"status": True, "allimported": False}
                return response
            else:
                response = {"status": True, "allimported": True}
                return response

        except:
            response = {"status": False, "allimported": False, "message": 'Failure during data download'}
            return response

    def deleteUnfinishedDownloads(self):
        deleted_areas = []
        failed_deletes = []
        bypassed_deletes = []
        for item_name in os.listdir(self.outputFolder):
            try:
                item_path = os.path.join(self.outputFolder, item_name)
                for area in self.surveyList:
                    if area.lower() in item_name.lower():
                        if self.usercutoff != None:
                            creation_time = os.path.getctime(item_path)
                            cutoff = time() - (self.usercutoff*60*60)
                        if(self.usercutoff == None or creation_time > cutoff):
                            if not os.path.exists(item_path):
                                failed_deletes.append(item_name)
                                break
                            if os.path.isdir(item_path) or os.path.isfile(item_path):
                                if os.path.isdir(item_path):
                                    shutil.rmtree(item_path)
                                else:
                                    os.remove(item_path)
                                deleted_areas.append(item_name)
                                break
                        else:
                            bypassed_deletes.append(item_name)
            except Exception as e:
                tlogger.error(f"Tried deleting {item_path} but ran into {e}")
                failed_deletes.append(item_name)
        return {"status": True, "alldeleted": False if len(failed_deletes) != 0 else True, "deletedareas": deleted_areas, "faileddeletes": failed_deletes, "bypasseddeletes": bypassed_deletes}