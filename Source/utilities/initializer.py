# utilities\initializer.py

from os import path, remove, environ
import platform
import shutil
import sys
import tempfile
import traceback
import zipfile

import config
from .runchild import RunChild
from template_logger import tlogger


# Perform one-time initialization.
# The user will be prompted to quit or continue.
# If continuing then the libraries will be installed.

def askToProceed():
    # Let user know they've a choice.
    # Returns False if quitting, True if proceeding.
    if hasBundledWheelhouse():
        print('''
The Python library needs to be initialized from the bundled wheelhouse
(this is normally a one-time operation). No Internet connection is required.''')
    else:
        print('''
The Python library needs to be initialized (this is normally a one-time
operation). You must be connected to the Internet for this operation to
succeed.''')
    print()
    response = input('Enter "p" to proceed, anything else to quit: ')
    if response and len(response) >= 1:
        tlogger.info('askToProceed: response == "p"')
        return 'p' == response[0].lower()
    else:
        tlogger.info('askToProceed: response != "p"')
        return False

def notifyCompletion(status: bool, message: str, showVerboseMessage: bool):
    tlogger.info(f'notifyCompletion: status={status}, message={message}')
    if not status:
        print('An error occurred during initialization:')
        print(message)
    else:
        print('The initialization completed without error')
        if showVerboseMessage:
            print(message)

    tlogger.info(f'Initialization completed with status={status}')
    return status

def getPythonVersion():
    ''' Determine current Python version (major.minor.patch).
    Used for identifying required GDAL library wheel.
    Returns tuple (versionString, errorMessage)'''
    pythonVersion = platform.python_version()
    if pythonVersion in config.get("supportedPythonVersions"):
        return(pythonVersion, False)
    else:
        return (pythonVersion, f'Invalid Python version found: {sys.version}')

def hasBundledWheelhouse():
    if not config.isPyzFile:
        return False
    try:
        with zipfile.ZipFile(sys.argv[0]) as archive:
            return "wheelhouse/requirements.txt" in archive.namelist()
    except (OSError, zipfile.BadZipFile):
        return False

def installLibrariesFromWheelhouse(showVerboseMessage):
    archive_path = sys.argv[0]
    with zipfile.ZipFile(archive_path) as archive:
        members = archive.namelist()
        wheel_members = [
            member for member in members
            if member.startswith("wheelhouse/") and member.lower().endswith(".whl")
        ]
        requirements_member = "wheelhouse/requirements.txt"
        if not wheel_members or requirements_member not in members:
            return False, "The bundled Python wheelhouse is incomplete."

        with tempfile.TemporaryDirectory(prefix="ssurgo-wheelhouse-") as wheelhouse:
            for member in wheel_members:
                destination = path.join(wheelhouse, path.basename(member))
                with archive.open(member) as source, open(destination, "wb") as target:
                    shutil.copyfileobj(source, target)
            requirements_path = path.join(wheelhouse, "requirements.txt")
            with archive.open(requirements_member) as source, open(requirements_path, "wb") as target:
                shutil.copyfileobj(source, target)

            cmd = [
                sys.executable, "-m", "pip", "install", "--no-index",
                "--find-links", wheelhouse, "-r", requirements_path,
            ]
            start_message = "Installing Python libraries from the bundled wheelhouse"
            tlogger.info(start_message)
            if showVerboseMessage:
                print(start_message)
            status, child_message = RunChild.runSub(cmd, showVerboseMessage)
            if status:
                return True, "Libraries installed from the bundled wheelhouse"
            return False, "Failure installing libraries from the bundled wheelhouse" + child_message

def installGdalWindows(showVerboseMessage: bool, versionString: str):

    # Identify the Wheel file
    # We assume that the config.py definition uses "/" folder separators for the Whl path.
    whl = (config.get("gdalWheel"))[versionString]
    if config.isPyzFile == True:
        # Case: IN a PYZ, extract the file
        try:
            wfn = whl.split('/').pop()
            tail = 'utilities\\initialize.pyc'
            zippath = __file__[0:(len(__file__) - len(tail)) - 1]
            fileLocation = zippath.split('\\')
            fileLocation.pop()
            fileLocation = '\\'.join(fileLocation)
            fileLocation = path.join(fileLocation, wfn)
            extractMsg = f'installGdal(): extracting GDAL from whl={whl} at zippath={zippath} to fileLocation={fileLocation}'
            tlogger.info(extractMsg)
            if showVerboseMessage: print(extractMsg)
            with zipfile.ZipFile(zippath, mode='r') as archive:
                with archive.open(whl) as whlObject:
                    with open(fileLocation, 'wb') as outfile:
                        shutil.copyfileobj(whlObject, outfile)
        except Exception as e:
            tlogger.critical('Failed to extract GDAL Wheel: ' + str(e))
            tlogger.critical(traceback.format_exc())
            return (False, 'Failed to open GDAL Wheel: ' + str(e))
        cmd = [sys.executable, "-m", "pip", "install", fileLocation]
    else:
        # Case: Not in a PYZ, find the file in its expected location
        scriptLocation = sys.argv[0].split('\\')
        scriptLocation.pop()
        scriptLocation = '\\'.join(scriptLocation)
        whl = path.join(scriptLocation, whl.replace('/', '\\'))
        if not path.isfile(whl):
            errormessage = f'Whl file ({whl}) does not exist'
            tlogger.critical(errormessage,stack_info=True)
            return (False, errormessage)
        cmd = [sys.executable, "-m", "pip", "install", whl]

    # Perform the installation
    try:
        runsubStartMsg = f'Performing runsub with cmd={cmd}'
        if showVerboseMessage: print(runsubStartMsg)
        (status, childMessage) = RunChild.runSub(cmd, showVerboseMessage)
        if status:
            errormessage = "OSGeo (GDAL/OGR) libraries not found, will install for current user" + childMessage
        else:
            errormessage = "Failure installing OSGeo (GDAL/OGR) libraries" + childMessage
            tlogger.critical(errormessage,stack_info=True)
            return (False, errormessage)
    except Exception as e:
        tlogger.critical('Runchild failure: ' + str(e))
        tlogger.critical(traceback.format_exc())
        return (False, 'Runchild failure:  ' + str(e))

    # try listing installation
    try:
        cmd = f'"{sys.executable}" -m pip freeze'
        runsubPipFreezeMsg = f'Performing runsub with cmd={cmd}'
        tlogger.info(runsubStartMsg)
        if showVerboseMessage: print(runsubPipFreezeMsg)
        (status, childMessage) = RunChild.runSub(cmd, showVerboseMessage)
        if status:
            message = "OSGeo (GDAL/OGR) libraries installed"
            if config.isPyzFile == True:
                if path.isfile(fileLocation):
                    try:
                        remove(fileLocation)
                        return (True, message)
                    except Exception as e:
                        errormessage = 'Unexpected error during PYZ GDAL file deletion of {fileLocation}.' + str(e)
                        tlogger.critical(errormessage)
                        tlogger.critical(traceback.format_exc())
                        return (False, errormessage)
                else:
                    errormessage = f'Failure deleting unzipped wheel f{whl}'
                    return (False, errormessage)
            else:
                return (True, message)
        else:
            errormessage = 'Unexpected error during OSGeo (GDAL/OGR) installation.' + childMessage
            tlogger.critical(errormessage,stack_info=True)
            return (False, errormessage)
    except Exception as e:
        tlogger.critical('pip freeze failure: ' + str(e))
        tlogger.critical(traceback.format_exc())
        return (False, 'pip freeze failure:  ' + str(e))

def installGdalUbuntu(showVerboseMessage: bool):
    def installCmd(cmd):
        if cmd == "pip install GDAL":
            (status, message, gdalVersion) = getOgrinfo()
            if status:
                cmd += f'=={gdalVersion}'
            else:
                return(False, message)
        try:
            runsubStartMsg = f'Performing runsub with cmd={cmd}'
            tlogger.info(runsubStartMsg)
            if showVerboseMessage: print(runsubStartMsg)
            (status, childMessage) = RunChild.runSub(cmd, showVerboseMessage)
            if status:
                errormessage = "{} successfully ran".format(cmd)
                tlogger.info(errormessage)
                return (True, errormessage)
            else:
                errormessage = "Failure running the {} command".format(cmd) + childMessage
                tlogger.critical(errormessage,stack_info=True)
                return (False, errormessage)
        except Exception as e:
            tlogger.critical('Runchild failure: ' + str(e))
            tlogger.critical(traceback.format_exc())
            return (False, str(e))

    def getOgrinfo() -> tuple[bool, str, str]:
        '''To properly install gdal for Ubuntu, we must be able to grab the version that is available in the repository'''
        cmd = "ogrinfo --version"
        try:
            runsubStartMsg = f'Performing runsub with cmd={cmd}'
            tlogger.info(runsubStartMsg)
            if showVerboseMessage: print(runsubStartMsg)
            (status, gdalVersion) = RunChild.runSub(cmd, showVerboseMessage)
            if status:
                #Format the response from ogrinfo --version to just return the number I.E: 3.6.2
                gdalVersion = gdalVersion.split(", ")
                gdalVersion.pop()
                gdalVersion = "".join(gdalVersion)
                gdalVersion = gdalVersion.split(" ")
                gdalVersion = gdalVersion.pop()
                errormessage = f'{cmd} successfully ran'
                tlogger.info(errormessage)
                tlogger.info("GDAL Version found from repository: " + gdalVersion)
                return(True, errormessage, gdalVersion)
            else:
                errormessage = "Failure retrieving GDAL version from repository: " + gdalVersion
                tlogger.critical(errormessage,stack_info=True)
                return(False, errormessage, "")
        except Exception as e:
            tlogger.critical('Error retrieving ogrinfo: ' + str(e))
            tlogger.critical(traceback.format_exc())
            return(False, str(e), "error")

    #Commands needed to install gdal on a Ubuntu machine
    cmdList = [
        "sudo add-apt-repository ppa:ubuntugis/ppa -y",
        "sudo apt-get install python3-pip -y",
        "sudo apt-get update -y",
        "sudo apt-get install gdal-bin -y",
        "sudo apt-get install libgdal-dev -y",
        "export CPLUS_INCLUDE_PATH=/usr/include/gdal",
        "export C_INCLUDE_PATH=/usr/include/gdal",
        "pip install GDAL"
    ]

    for cmd in cmdList:
        (status, message) = installCmd(cmd)
        if not status: return(status, message)
    return(status, "Successfully intialized Ubuntu GDAL")

def installedVersion(libraryName):
    '''Version of an installed distribution, or None if it is not installed.'''
    from importlib.metadata import version, PackageNotFoundError
    try:
        return version(libraryName)
    except PackageNotFoundError:
        return None

def installLibrariesViaInternet(showVerboseMessage):
    installLibrariesViaInternet = config.get("installLibrariesViaInternet")
    if installLibrariesViaInternet:
        librariesToInstall = []
        pinnedVersions = config.get("pinnedLibraryVersions")
        tlogger.info('installLibrariesViaInternet(): checking for unavailable libraries')
        for libraryName in installLibrariesViaInternet:
            pinnedVersion = pinnedVersions.get(libraryName)
            try:
                print(libraryName)
                importStatement = f'import {libraryName}'
                exec(importStatement)
                # Installed, but a different version than the pinned one must be replaced.
                if pinnedVersion and installedVersion(libraryName) != pinnedVersion:
                    raise ImportError(f'{libraryName} is not version {pinnedVersion}')
            except Exception as ex:
                librariesToInstall.append(f'{libraryName}=={pinnedVersion}' if pinnedVersion else libraryName)

        if librariesToInstall:
            # Use the interpreter running SSURGO Portal so the libraries land in the same Python.
            cmd = f'"{sys.executable}" -m pip install ' + " ".join(librariesToInstall)
            internetInstallStartMsg = f'Installing library(ies) via Internet using cmd={cmd}'
            tlogger.info(internetInstallStartMsg)
            print(internetInstallStartMsg)
            (status, childMessage) = RunChild.runSub(cmd, showVerboseMessage)
            tlogger.info(f"Library installation status: {status}, childMessage={childMessage}")
            if status and not showVerboseMessage:
                print("Libraries installed")
            elif status:
                print(f"Libraries installed, childMessage={childMessage}")
            else:
                errormessage = "Failure installing libraries via Internet" + childMessage
                tlogger.critical(errormessage,stack_info=True)
                return (False, errormessage)

            # try listing installation
            cmd = f'"{sys.executable}" -m pip freeze'
            if showVerboseMessage:
                print("Checking freeze list")
            (status, childMessage) = RunChild.runSub(cmd, showVerboseMessage)
            if status:
                message = f"Freeze list = {childMessage}"
                # Clean up after ourselves
                return (True, message)
            else:
                errormessage = f'Unexpected error during Internet library check, childMessage={childMessage}'
                tlogger.critical(errormessage,stack_info=True)
                return (False, errormessage)

        else:
            noInstallationRequiredMsg = '...no Internet Library installation(s) required'
            tlogger.info(noInstallationRequiredMsg)
            return (True, noInstallationRequiredMsg)

def logSystemInfo() -> tuple[str, str, str]:
    '''Log information about the system to assist in debugging. Returns version, error message and distro'''
    distro = ""
    (versionString, versionErrorMessage) = getPythonVersion()
    tlogger.info("Python Version running: {}".format(versionString))
    tlogger.info("Python executing location: {}".format(sys.executable))
    tlogger.info("Py Python Versions found: {}".format(RunChild.runSub("py -0p", False)))
    path_env = environ.get("PATH")
    if "Python" in path_env:
        path_env = path_env.split(";" if config.osType == "Windows" else ":")
        python_path_env = []
        for item in path_env:
            if "Python" in item:
                python_path_env.append(item)
        tlogger.info(f"Python environment path: {python_path_env}")
    else:
        tlogger.warning("A path with 'Python' was not found in the environment variables")
    if(config.osType == "Windows"):
        #Log information about the windows operating machine
        tlogger.info("Operating System in use: {} {}. Processor type: {}.".format(config.osType, platform.version(), platform.machine()))
    elif(config.osType == "Linux"):
        #Try and get Linux distribution
        try:
            with open("/etc/issue") as f:
                distro = f.read().lower().split()[0]
                f.close()
        except:
            distro = "Unable to find distro file"
        #Log information about the Linux operating machine
        tlogger.info("Operating System in use: {} {}. Processor type: {}.".format(config.osType, distro, platform.machine()))
    else:
        #Attempt to log random operating system types. This code has not been tested.
        tlogger.warning("Operating System is neither Windows nor Linux.")
        distro = "unknown"
        tlogger.info("Operating System in use: {} {}. Processor type: {}.".format(config.osType, distro, platform.machine()))
    return versionString, versionErrorMessage, distro

def performInitialization(showVerboseMessage: bool):
    # Perform initialization
    # Usage: (status, message) = performInitialization

    # Proceed?
    if not askToProceed():
        return (False, "Canceled")

    (versionString, versionErrorMessage, distro) = logSystemInfo()

    #Check to see if the python installation is supported.
    if versionErrorMessage != False:
        #Set message to avoid an Unbound Error
        message = versionErrorMessage
        tlogger.debug(versionErrorMessage)
        input("The executing version of Python {} is not currently supported by SSURGO Portal. The supported versions are between {} and {}. Press Enter to continue."
                .format(versionString, config.get("supportedPythonVersions")[0], config.get("supportedPythonVersions")[-1]))
        return (False, versionErrorMessage)
    if hasBundledWheelhouse():
        status, message = installLibrariesFromWheelhouse(showVerboseMessage)
    else:
        # Install GDAL wheel if needed. If import works then no installation is needed.
        try:
            from osgeo import ogr, osr, gdal
            status = True
        except:
            if config.osType == "Windows":
                (status, message) = installGdalWindows(showVerboseMessage, versionString)
            elif config.osType == "Linux":
                if distro == "ubuntu":
                    (status, message) = installGdalUbuntu(showVerboseMessage)
                else:
                    status = True
                    message = """Your Linux Distribution: {}, is not supported to automatically install GDAL. In order for SSURGO Portal to run properly, you must
                    install this library independently. All other libraries will be installed. Press Enter to continue.""".format(distro)
                    tlogger.warning(message)
                    input(message)
            else:
                return(False, "You are running an unsupported operating system.")
        if status:
            status, message2 = installLibrariesViaInternet(showVerboseMessage)
            try:
                message = message + '\n' + message2
            except NameError:
                message = message2

    return notifyCompletion(status, message, showVerboseMessage)
