from fileinput import close
from posixpath import splitext
import sqlite3, webbrowser, sys, json, os, shutil, io, config, threading, subprocess
from datetime import datetime, date
from json import JSONEncoder
from zipfile import ZipFile, is_zipfile
from dlcore import dispatch
from dlcore.SSURGODownloader import BulkDownloader
from dlcore import python_downloader
from time import sleep
from template_logger import tlogger

firstRun = True

if config.isPyzFile:
    ssurgo_portal_ui = 'resources/ssurgo_portal_UI.html'
else:
    fullPath = './SSURGO_TEMPLATE/pyz'
    ssurgo_portal_ui = fullPath + '/resources/ssurgo_portal_UI.html'

try:
    from bottle import run, template, request, response, route, post, static_file, TEMPLATES, Bottle, BaseRequest, redirect
    import requests
    # Downloader jobs are local JSON requests and can contain thousands of SSA
    # filenames. Bottle's default 100 KB request limit rejects large selections.
    BaseRequest.MEMFILE_MAX = 16 * 1024 * 1024
except:
    pass

webpage = Bottle()

# Scripts, styles, and fonts are always checked against the server, so a new version never
# runs with an old copy from the browser cache. This works in every browser, and the
# Clear-Site-Data header is kept as well.
@webpage.hook('after_request')
def requireRevalidationForStaticFiles():
    if request.path.startswith(('/static/', '/uswds/', '/leaflet/')):
        response.set_header('Cache-Control', 'no-cache')
#logic to process template files from a PYZ file
if config.isPyzFile:
    #PYZ variables
    tail = '\\dphost\\webpage.py'
    zippath = __file__[0:(len(__file__) - len(tail))]
    def render_template(filePath):
        """Used to get templates from a PYZ file. Valid arguments for this method are plaintext and template"""
        with ZipFile(zippath) as dpzip:
            with io.TextIOWrapper(dpzip.open(filePath), encoding='utf-8') as templateResult:
                content = templateResult.readlines()
                plaintext = ''.join(content)
        dpzip.close()
        # Is there a difference between returning the plain text vs a template(plaintext) object?
        """     Yes when doing template(plaintext) the python code is executed. This will cause parts of the template that rely
            on python variables not to load"""
        try:
            return plaintext
        except:
            return print('error in render_template')

def defaultconverter(o):
    """Converts a date time into a more user friendly format"""
    if isinstance(o, datetime.date):
        return o.isoformat()
#-----------------------------------Bottle Route methods-------------------
@webpage.route('/tlogger/<logmsg>')
def post_log(logmsg):
    msgType, msgTxt = logmsg.split(':')
    if msgType == 'debug':
        tlogger.debug(msgTxt)
    elif msgType == 'warning':
        tlogger.warning(msgTxt)
    elif msgType == 'error':
        tlogger.error(msgTxt)
    elif msgType == 'critical':
        tlogger.critical(msgTxt)
    #Gets both 'info' messages and any incorrectly formatted msgTypes.
    else:
        tlogger.info(msgTxt)

@webpage.get('/checkInternet')
def checkInternetConnection() -> tuple[bool, int, str, str]:
    from requests import get, HTTPError, ConnectionError, head, Response
    '''Check to see if we can access the internet. Returns status and message.'''
    url = config.get('wssUrl') + "app/"
    try:
        wssResponse = head(url, timeout=5)
        response = {
            'status' : True if wssResponse.status_code == 200 else False
            ,'wss_status_code' : wssResponse.status_code
            ,'message': 'Host is able to communicate with WSS' if wssResponse.status_code == 200 else 'Host is unable to communicate with WSS'
            ,'url': wssResponse.url
        }
        return response
    except HTTPError as e:
        message = "HTTPError error, unable to communicate with WSS."
        tlogger.error(message + "\n" + e.args[0].args[0])
        response = {
            'status': False
            ,'wss_status_code': 400
            ,'message': message
            ,'errormessage': e.args[0].args[0]
        }
        return response
    except ConnectionError as e:
        message = "Connection error, unable to communicate with WSS. User may be disconnected from the internet."
        tlogger.error(message + '\n' + e.args[0].args[0])
        response = {
            'status': False
            ,'status_code': 500
            ,'message': message
            ,'errormessage': e.args[0].args[0]
        }
        Response.status_code = 500
        return response
    except Exception as e:
        message = "Unknown error, unable to communicate with WSS. User may be disconnected from the internet."
        tlogger.error(message + '\n' + str(e))
        response = {
            'status': False
            ,'status_code': 500
            ,'message': message
            ,'errormessage': e.args[0].args[0]
        }
        Response.status_code = 500
        return response

@webpage.get('/SSURGOPortalURL')
def getSSURGOPortalURL():
    return config.get("versionURLs")["SSURGOPortalURL"]

@webpage.route('/getVersion')
def get_version():
    versionURLs = config.get("versionURLs")

    # Preserve the legacy Web Soil Survey request in perpetuity. The request is
    # intentionally sent on every Portal startup so existing server-side session
    # logging continues. Its response is not used for update decisions, and a
    # failure must never prevent Portal from starting or checking GitHub.
    try:
        requests.get(versionURLs["sessionLogURL"], timeout=10)
    except Exception as sessionLogError:
        tlogger.warning(f"Unable to send SSURGO Portal session-start request: {sessionLogError}")

    # GitHub is the authoritative source for the current public Portal version.
    # Errors might be caused by no internet connection, local IT restrictions,
    # GitHub being unavailable, or the version file being missing.
    try:
        verResp = requests.get(versionURLs["versionCheckURL"], timeout=10)
        if verResp.status_code == 200:
            return verResp.text.strip()
        response.status = 500
        return f'Error fetching version information: HTTP {verResp.status_code}'
    except Exception as e:
        response.status = 500
        return 'Error: ' + str(e)

@webpage.route('/startUp')
def getStartupInfo():
    checkVersionInfo()
    redirect('/SSURGOPortalUI')

#get request. Used on initial load. Imediately after initial load a post request is issued by ssurgo_portal_scripts.js to get the folder tree.
@webpage.route('/SSURGOPortalUI')
def display_SSURGOPortalUI():
    if config.isPyzFile == True:
        rendered_ssurgo_portal_ui = render_template(ssurgo_portal_ui)
        output = template(rendered_ssurgo_portal_ui)
    else:
        output = template(ssurgo_portal_ui)
    return output

#This can also be represented by @route('/start', method = 'post')
@webpage.post('/SSURGOPortalUI')
def ssurgoPortalUI_request():
    response = dispatch.Dispatch.dispatch(request.json)
    return response

@webpage.post('/bulkssadownload')
def bulkssadownload():
    bulkD = BulkDownloader(request.json)
    response = bulkD.bulkDownload
    return response

@webpage.post('/pythonDownloader/start')
def pythonDownloaderStart():
    try:
        x=request.json or {}; response.content_type='application/json'
        return json.dumps(python_downloader.start(x.get('destination',''),x.get('overwrite',False),x.get('items',[])))
    except Exception as error:
        tlogger.error(f'Unable to start Python downloader: {error}'); response.status=400
        return json.dumps({'error':str(error)})

@webpage.get('/pythonDownloader/status/<job_id>')
def pythonDownloaderStatus(job_id):
    try: response.content_type='application/json'; return json.dumps(python_downloader.status(job_id))
    except KeyError as error: response.status=404; return json.dumps({'error':str(error)})

@webpage.post('/pythonDownloader/cancel/<job_id>')
def pythonDownloaderCancel(job_id):
    try: response.content_type='application/json'; return json.dumps(python_downloader.cancel(job_id))
    except KeyError as error: response.status=404; return json.dumps({'error':str(error)})

@webpage.post('/uploadBlob')
def uploadBlob():
    """This method takes the information held in the browsers memory and saves the zip file onto the users machine."""

    filename = request.forms.filename
    print(filename)
    location = request.forms.location
    print(location)
    overwrite = request.forms.overwrite
    print(overwrite)
    upload = request.files.get('file')
    print(upload.filename)

    if upload:
        blob = upload.file.read()
        filepath = filename

        if location:
            filepath = os.path.join(location, filename)

        if overwrite == "1":
            with open(filepath, 'wb') as f:
                print(filepath)
                f.write(blob)
        else:
            with open(filepath, 'xb') as f:
                print(filepath)
                f.write(blob)

        return json.dumps({"success": True})
    else:
        return json.dumps({"success": False})

@webpage.post('/uncompress')
def uncompress():

    location = request.forms.location
    print(location)
    overwrite = request.forms.overwrite
    print(overwrite)
    file = request.forms.file
    print(file)

    if file:
        zippath = os.path.join(location, file)
        folderpath = os.path.splitext(zippath)[0]

        if(not os.path.exists(zippath)):
            return json.dumps({"success": False, "message": "File doesn't exist."})

        if not is_zipfile(zippath):
            return json.dumps({"success": False, "message": "File is not a zip file."})

        with ZipFile(zippath, "r") as zip_ref:
            for member in zip_ref.infolist():
                file_path = os.path.join(location, member.filename)
                if (not os.path.exists(file_path)) or (overwrite == "1"):
                    zip_ref.extract(member, location)

        os.remove(zippath)
        return json.dumps({"success": True, "message": f"{file} extracted to: {location}"})


@webpage.get('/logFile')
def getLogFile():
    if config.isPyzFile:
        return os.path.dirname(zippath)
    else:
        return os.getcwd()

@webpage.post('/shutdownPortal')
def shutdownPortal():
    """Terminate SSURGO Portal after the update page has been opened."""
    if not config.isPyzFile:
        return ''

    def delayedShutdown():
        # Give Bottle time to finish the HTTP response before terminating.
        sleep(0.5)
        os._exit(0)

    threading.Thread(target=delayedShutdown, daemon=True).start()
    response.status = 204
    return ''


@webpage.post('/close')
def kill_server():
    if config.isPyzFile:
        sys.stderr.close()
    else:
        print("KILL SERVER COMMAND")

@webpage.get('/serverStatus')
def is_server_running():
    return

#Checks if a file already exists & returns a boolean
@webpage.post('/fileExists')
def fileExists():
    failedFolders = []
    for folder in request.json:
        if not os.path.exists(folder):
            failedFolders.append(folder)
    return json.dumps({"failedfolders" : failedFolders})

#Returns static files like JS and CSS
@webpage.route('/static/<filename>')
def server_static(filename):
    if config.isPyzFile:
        with ZipFile(zippath) as dpzip:
            with io.TextIOWrapper(dpzip.open('resources/' + filename), encoding='utf-8') as templateResult:
                content = templateResult.readlines()
                plaintext = ''.join(content)
            dpzip.close()
            return template(plaintext)
    else:
        return static_file(filename, fullPath + "/resources/")

#Returns static files like JS and CSS
@webpage.route('/static/js/<filename>')
def server_static_js(filename):
    if config.isPyzFile:
        with ZipFile(zippath) as dpzip:
            with io.TextIOWrapper(dpzip.open('resources/' + filename), encoding='utf-8') as templateResult:
                content = templateResult.readlines()
                plaintext = ''.join(content)
            dpzip.close()
            response.body = plaintext
            response.content_type = "text/javascript"
            return response
    else:
        return static_file(filename, fullPath + "/resources/", mimetype="text/javascript")

#Create a route that allows for a more structured debugging experience. Since the sapoly.geojson file is saved outside of the pyz,
#we do not need to worry about specially handling this file.
@webpage.route('/static/sapoly.geojson')
def load_sapoly():
    if config.isPyzFile:
        # The file is kept beside the .pyz, the same folder the download code uses.
        return static_file("sapoly.geojson", root=os.path.dirname(os.path.abspath(sys.argv[0])))
    else:
        return static_file("sapoly.geojson", fullPath + "/resources/")

#Load sub html components such as the NRCS logo and text
@webpage.route('/static/SubComponents/HtmlComponents/<filename>')
def get_html_components(filename):
    if config.isPyzFile == True:
        rendered_html_component = render_template('resources/SubComponents/HtmlComponents/' + filename)
        output = template(rendered_html_component)
    else:
        output = template(fullPath + '/resources/SubComponents/HtmlComponents/' + filename)
    return output

#Load any sub component js items
@webpage.route('/static/SubComponents/JsComponents/<filename>')
def get_html_components_scripts(filename):
    if config.isPyzFile:
        with ZipFile(zippath) as dpzip:
            with io.TextIOWrapper(dpzip.open('resources/SubComponents/JsComponents/' + filename), encoding='utf-8') as templateResult:
                content = templateResult.readlines()
                plaintext = ''.join(content)
            dpzip.close()
            response.body = plaintext
            response.content_type = "text/javascript"
            return response
    else:
        return static_file(filename, fullPath + "/resources/SubComponents/JsComponents/", mimetype="text/javascript")

@webpage.route('/static/SubComponents/JsComponents/<subfolder>/<filename>')
def get_nested_html_components_scripts(subfolder, filename):
    if config.isPyzFile:
        with ZipFile(zippath) as dpzip:
            with io.TextIOWrapper(dpzip.open('resources/SubComponents/JsComponents/' + subfolder + '/' + filename), encoding='utf-8') as templateResult:
                content = templateResult.readlines()
                plaintext = ''.join(content)
            dpzip.close()
            response.body = plaintext
            response.content_type = "text/javascript"
            return response
    else:
        return static_file(filename, fullPath + "/resources/SubComponents/JsComponents/" + subfolder, mimetype="text/javascript")

@webpage.route('/static/css/<filename>')
def get_css(filename):
    if config.isPyzFile:
            response.body = render_template('resources/css/' + filename)
            response.content_type = "text/css; charset=UTF-8"
            return response
    else:
        return static_file(filename, fullPath + "/resources/css/")

#Returns images. CAN ONLY ACCCEPT SVG FILES.
@webpage.route('/static/images/<filename>')
def get_image(filename):
    if config.isPyzFile:
        response.body = render_template('resources/images/' + filename)
        response.content_type = "image/svg+xml"
        return response
    else:
        return static_file(filename, fullPath + "/resources/images/", "image/svg+xml")

@webpage.route('/static/services/<filename>')
def get_services(filename):
    if config.isPyzFile:
        with ZipFile(zippath) as dpzip:
            with io.TextIOWrapper(dpzip.open('resources/services/' + filename), encoding='utf-8') as templateResult:
                content = templateResult.readlines()
                plaintext = ''.join(content)
            dpzip.close()
            response.body = plaintext
            response.content_type = "text/javascript"
            return response
    else:
        return static_file(filename, fullPath + "/resources/services/", mimetype="text/javascript")

@webpage.route('/static/JsLibrary/<library>/<filename>')
def server_library(library, filename):
    if config.isPyzFile:
        with ZipFile(zippath) as dpzip:
            with io.TextIOWrapper(dpzip.open("resources/SubComponents/JsLibraries/" + library +"/"+ filename), encoding='utf-8') as templateResult:
                content = templateResult.readlines()
                plaintext = ''.join(content)
            dpzip.close()
            response.body = plaintext
            response.content_type = "text/javascript"
            return response
    else:
        return static_file(filename, fullPath + "/resources/SubComponents/JsLibraries/" + library, mimetype="text/javascript")

#Leaflet Routes
@webpage.route('/leaflet/javascript/<filename>')
def get_leaflet_javascript(filename):
    if config.isPyzFile:
        with ZipFile(zippath) as dpzip:
            with io.TextIOWrapper(dpzip.open('resources/leaflet/javascript/' + filename), encoding='utf-8') as templateResult:
                content = templateResult.readlines()
                plaintext = ''.join(content)
            dpzip.close()
            return plaintext
    else:
        return static_file(filename, fullPath + "/resources/leaflet/javascript/")

@webpage.route("/leaflet/css/<filename>")
def get_leaflet_css(filename):
    if config.isPyzFile:
            response.body = render_template('resources/leaflet/css/' + filename)
            response.content_type = "text/css; charset=UTF-8"
            return response
    else:
        return static_file(filename, fullPath + "/resources/leaflet/css/")

#USWDS Routes
@webpage.route('/uswds/javascript/<filename>')
def server_static(filename):
    if config.isPyzFile:
        with ZipFile(zippath) as dpzip:
            with io.TextIOWrapper(dpzip.open('resources/uswds/javascript/' + filename), encoding='utf-8') as templateResult:
                content = templateResult.readlines()
                plaintext = ''.join(content)
            dpzip.close()
            return plaintext
    else:
        return static_file(filename, fullPath + "/resources/uswds/javascript/")

@webpage.route("/uswds/css/<filename>")
def get_uswds_css(filename):
    if config.isPyzFile:
            response.body = render_template('resources/uswds/css/' + filename)
            response.content_type = "text/css; charset=UTF-8"
            return response
    else:
        return static_file(filename, fullPath + "/resources/uswds/css/")

@webpage.route('/uswds/img/<filename>')
def get_uswds_image(filename):
    if config.isPyzFile:
        response.body = render_template('resources/uswds/images/' + filename)
        response.content_type = "image/svg+xml"
        return response
    else:
        return static_file(filename, fullPath + "/resources/uswds/images/", "image/svg+xml")

@webpage.route('/uswds/img/<iconType>/<filename>')
def get_nested_uswds_image(iconType, filename):
    if config.isPyzFile:
        response.body = render_template(f'resources/uswds/images/{iconType}/{filename}')
        response.content_type = "image/svg+xml"
        return response
    else:
        return static_file(filename, fullPath + "/resources/uswds/images/" + iconType, "image/svg+xml")

@webpage.route('/uswds/fonts/<fontFolder>/<filename>')
def get_font(fontFolder, filename):
        if config.isPyzFile:
            # Font files are binary; read the bytes rather than decoding them as text.
            fontMimeTypes = {'.woff2': 'font/woff2', '.woff': 'font/woff', '.ttf': 'font/ttf'}
            with ZipFile(zippath) as dpzip:
                fontBytes = dpzip.read('resources/uswds/fonts/' + fontFolder + '/' + filename)
            response.content_type = fontMimeTypes.get(os.path.splitext(filename)[1].lower(), 'application/octet-stream')
            return fontBytes
        else:
            return static_file(filename, fullPath + "/resources/uswds/fonts/" + fontFolder)

#Called from __main__.py.
def checkVersionInfo():
    cookieVersion = request.get_cookie("ApplicationVersion")
    configVersion = config.get("versionInformation")
    # Only a new application version clears this site's cached files, so the
    # browser loads the new UI, scripts, and styles. The cookie lasts ten years so
    # the cache is not cleared again just because the browser was restarted.
    newVersion = cookieVersion != configVersion["ApplicationVersion"]
    if newVersion:
        response.set_header("Clear-Site-Data", '"cache"')
    # These session cookies are needed on every startup, so they are always set.
    TEMPLATES.clear()
    webpage.reset()
    response.set_cookie("ApplicationVersion", configVersion["ApplicationVersion"], samesite='Strict', max_age=60 * 60 * 24 * 365 * 10)
    response.set_cookie("SQLiteSSURGOTemplateVersion", configVersion["SQLiteSSURGOTemplateVersion"], samesite='Strict')
    response.set_cookie("SSURGOVersion", configVersion["SSURGOVersion"], samesite='Strict')
    response.set_cookie("wssUrl", config.get("wssUrl"), samesite='Strict')
    response.set_cookie("wssDownloadUrl", config.get("wssDownloadUrl"), samesite='Strict')
    response.set_cookie("sdaUrl", config.get("sdaUrl"), samesite='Strict')
    response.set_cookie("sdaPostRestUrl", config.get("sdaPostRestUrl"), samesite='Strict')

def _serveInBackground(kwargs):
    # Run bottle in its own thread and log any failure, so a dead server is visible in the log.
    try:
        run(**kwargs)
    except Exception as e:
        tlogger.critical(f"SSURGO Portal web server stopped with an error: {e}", stack_info=True)

def _waitForServer(host, port, timeoutSeconds=60):
    # True once something accepts connections on host:port, False if it never does.
    import socket
    import time
    deadline = time.time() + timeoutSeconds
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1):
                return True
        except OSError:
            time.sleep(0.25)
    return False

def _openBrowserWhenServerReady(url, host, port):
    if _waitForServer(host, port):
        webbrowser.open(url, 1, True)
    else:
        tlogger.critical(f"SSURGO Portal web server did not start listening on {host}:{port}; browser not opened.")

def runServer():
    """Run Bottle on the main Python thread for the lifetime of Portal.

    The browser opener remains a daemon helper, but the web server must keep the
    main thread alive. Returning from main() begins interpreter shutdown, after
    which concurrent.futures rejects new downloader work with
    "cannot schedule new futures after interpreter shutdown".
    """
    kwargs = {"app": webpage, "host": "127.0.0.1", "port": 8083}
    if not config.isPyzFile:
        kwargs["debug"] = True
    threading.Thread(
        target=_openBrowserWhenServerReady,
        args=('http://127.0.0.1:8083/startUp', '127.0.0.1', 8083),
        daemon=True
    ).start()
    # Intentionally block here until the Portal server stops.
    run(**kwargs)

def runServerDebugging(argv):
    if config.isPyzFile:
        threading.Thread(target=run, kwargs={"app":webpage, "host":"127.0.0.1", "port":8083}).start()
    else:
        threading.Thread(target=run, kwargs={"app":webpage, "host":"127.0.0.1", "port":8083, "debug":True}).start()
    subprocess.run(argv)
