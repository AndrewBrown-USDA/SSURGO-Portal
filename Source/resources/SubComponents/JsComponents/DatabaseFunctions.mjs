//Eventually this will include other items related to the database
import * as Constants from "./Constants.mjs"
import { sendRequest } from "./GeneralHelpers.mjs"
import BrowserStorageFunctions from "./BrowserStorageFunctions.mjs"
import CheckboxTable from "./Tables/CheckboxTable.mjs"
import RasterFunctions from "./RasterFunctions.mjs"
import { databaseTable, importTable, databaseTreeViewTable } from "./Tables/TableInstances.mjs"
import SDVFunctions from "./SDVFunctions.mjs"
import ImportActivities from "./ImportActivities.mjs"
import FolderNavigation from "./FolderNavigation.mjs"

/**Contains all of the functions to modify, read, and import into the database. */
export default class DatabaseFunctions{
    constructor(){
        this.progressDisplayComp = document.getElementById("progressdisplay")
        this.isTabularOnly = null
        this.failedCounter = 0
        this.successCounter = 0
        this.createNewDbBtn = document.getElementById("createNewDbBtn");
    }

    async deleteCandidates(){
        //set values
        let stopProgress = false
        const subfolders = databaseTable.selectedCheckboxes
        const action = "delete";
        const continueDelete = await DatabaseFunctions.deleteDatabaseWarning()
        if(!continueDelete){
            return
        }
        this.progressDisplayComp.removeEventListener("onStopAction", e => {stopProgress=true});
        this.progressDisplayComp.addEventListener("onStopAction", e => {stopProgress=true});

        this.progressDisplayComp.progressTitle = "Deleting data...";
        this.progressDisplayComp.progressCounterMessage = `0 out of ${subfolders.length} records deleted`;
        this.progressDisplayComp.progressListButtonText = "Click to see list of deleted areas";

        this.progressDisplayComp.progressScreenSetup(subfolders, action);

        //Define scope variables
        let successfulFolders = []
        let failedFolders = []
        this.successCounter = 0
        this.failedCounter = 0
        //Determine tabular only
        this.isTabularOnly = document.getElementById('loadTabularData').checked
        for(const folder in subfolders){
            /*Stop button has a function. This function sets a global variable that will need to be reset at the end of the cancelation*/
            if(!stopProgress){
                this.progressDisplayComp.progressText = `Deleting ${subfolders[folder]} from your database...`;
                let deleteRequest = {
                    'request': Constants.deleteAreaSymbolRequest, 'database': Constants.GlobalVariables.databasePath, 'areasymbols' : [subfolders[folder]]
                }
                let response = await sendRequest(deleteRequest)
                //Response is good
                if (response && response.status){
                    successfulFolders.push(subfolders[folder])

                    this.progressDisplayComp.successValue++;
                    this.progressDisplayComp.progressCounterMessage = `${this.progressDisplayComp.successValue} out of ${subfolders.length} records deleted. ${this.progressDisplayComp.failValue} deletes failed.`;

                }
                //If the import response has a status of false
                else{
                    const errorData = {"areaname": subfolders[folder], "errormessage": response && response.errormessage ? response.errormessage : `Unknown error for ${subfolders[folder]}` }
                    failedFolders.push(errorData)
                    this.progressDisplayComp.failValue++;
                    this.progressDisplayComp.progressCounterMessage = `${this.progressDisplayComp.successValue} out of ${subfolders.length} records deleted. ${this.progressDisplayComp.failValue} deletes failed.`;
                    this.progressDisplayComp.populateErrorMessage(`${errorData.areaname}: Error Message: ${errorData.errormessage}`);
                }
            }
            else { //Import process stopped
                console.log('Stopped import')
                break
            }
        }

        this.progressDisplayComp.stop(successfulFolders, failedFolders, action, true);

        //hack for homePageContainer to show after delete
        $("#selectDatabasePage, #homePageContainer").toggle();
        databaseTable.selectedCheckboxes = [];
        await DatabaseFunctions.selectDatabase(Constants.GlobalVariables.databasePath.slice(0, (-Constants.GlobalVariables.databaseName.length - 1)), Constants.GlobalVariables.databasePath);
    }

    async importCandidates(skipPretest = true,  loadInSpatialOrder = false, loadspatialdatawithinsubprocess = false, isDissolve = true, includeSubRules = false){
        //set values
        let stopProgress = false;
        let subfolders = importTable.selectedCheckboxes;
        let success = true;
        /*Pre-import actions:
            First we check to see if the user is trying to import a deleted SSURGO folder
            Secondly we check to see if the user is trying to import 2 or more of the same SSURGO Area
            Finally we wait for user input if they are trying to import an area that already exists in the database
        */

        //Check if error validation text is present. If it is, that means Override Grid Size input is invalid.
        let validationText = document.getElementById("validationTextOverrideGridSize")
        if (validationText.style.display == "block") {
            // exit function and do not import since input is not valid
            return
        }

        //Check to see if the folder exists
        let deletedFolders = []
        let selectedFolderPaths = []
        for(let folder in subfolders){
            selectedFolderPaths.push(`${Constants.GlobalVariables.folderPath}/${subfolders[folder]}`)
        }
        deletedFolders = await FolderNavigation.doesPathExist(selectedFolderPaths)
        if(deletedFolders["failedfolders"].length != 0){
            document.getElementById('missingObjectModalBtn').click()
            //Clear any active listeners
            $("#closeMissingObjectModal").off()
            $("#closeMissingObjectModal").on("click", () => {FolderNavigation.selectSSAParentFolder(Constants.GlobalVariables.folderPath, false, undefined, false)})
            //Clear any active listeners
            $("#closeMissingObjectModalBtn").off()
            $("#closeMissingObjectModalBtn").on("click", () => {FolderNavigation.selectSSAParentFolder(Constants.GlobalVariables.folderPath, false, undefined, false)})
            document.getElementById('missingObjectModal').addEventListener('click', function(e) {
                if(e.target.className == 'usa-modal-overlay') {
                    document.getElementById("closeMissingObjectModalBtn").click()
                }
            })
            for(let folder in deletedFolders.failedfolders){
                //Remove all deleted folders from the selected list.
                let filterFolder = deletedFolders.failedfolders[folder].replace(`${Constants.GlobalVariables.folderPath}/`, "")
                function removeValue(value, index, arr){
                    if(value === filterFolder){
                        arr.splice(index, 1)
                        return true
                    }
                    return false
                }
                importTable.selectedCheckboxes = importTable.selectedCheckboxes.filter(removeValue)
            }
            return
        }
        //A check to see if the user is trying to import duplicate AOIs within an import action
        let containsDuplicateSSA = this.checkForDuplicateSSA(subfolders)
        if(containsDuplicateSSA){
            return
        }
        //Await user feedback if trying to import both SSURGO and STATSGO2 data.
        let overrideDiffDataSources = await this.checkForDifferentDataSource(subfolders)
        if(!overrideDiffDataSources){
            return
        }
        //Await user feedback if trying to import an AOI that aready exists in the DB.
        let overrideExistingSSA = await this.checkForExistingSSA()
        let action = "import"
        // //If no duplicates are found:
        if(overrideExistingSSA && overrideDiffDataSources){
            // // call progressDisplay class constructor to define elements

            this.progressDisplayComp.removeEventListener("onStopAction", e => {stopProgress=true});
            this.progressDisplayComp.addEventListener("onStopAction", e => {stopProgress=true});
            this.progressDisplayComp.progressTitle = "Importing data...";
            this.progressDisplayComp.progressCounterMessage = `0 out of ${subfolders.length} imports loaded`;
            this.progressDisplayComp.progressListButtonText = "Click to see list of imported areas";
            this.progressDisplayComp.progressScreenSetup(subfolders, action);

            let progressBarContainer = document.getElementById("progressBarSuccessContainerId")
            let loadingSpinner = document.getElementById("loadingSpinnerContainerId")
            let doneLoadingCheckmark = document.getElementById("doneLoadingImgId")
            let failedLoadingX = document.getElementById("failedLoadingImgId")
            Object.assign(progressBarContainer, {
                style: "display: initial",
            })
            Object.assign(loadingSpinner, {
                style: "display: none",
            })
            Object.assign(doneLoadingCheckmark, {
                style: "display: none",
            })
            Object.assign(failedLoadingX, {
                style: "display: none",
            })

            //Define scope variables
            let successfulFolders = []
            let failedFolders = []
            this.successCounter = 0
            this.failedCounter = 0
            //Determine tabular only
            this.isTabularOnly = document.getElementById('loadTabularData').checked
            /*
            //This functionality will be implemented Post Prototype.
            TODO: Enable spatial sort in SSURGO Portal UI
            //Determine spatial sorting
            loadInSpatialOrder = document.getElementById('spatialSort').checked*/
            //Determine if the user is not dissolving
            isDissolve = !document.getElementById('dissolve').checked
            includeSubRules = document.getElementById('includeInterpretationSubRules').checked
            let doGenerateRasters = document.getElementById('generateRaster').checked
            for(let folder in subfolders){
                /*Stop button has a function. This function sets a global variable that will need to be reset at the end of the cancelation*/
                if(!stopProgress){
                    if(
                        //If not generating rasters OR performing the last import, hide the stop button
                        (folder == subfolders.length -1 && !doGenerateRasters) ||
                        (folder == subfolders.length && doGenerateRasters)
                    ){
                        this.progressDisplayComp._hideStopButton = true
                    }
                    this.progressDisplayComp.progressText = `Importing ${subfolders[folder]} into your database...`;
                    let request = {
                        'request': Constants.importCandidatesRequest, 'database': Constants.GlobalVariables.databasePath, 'root' : Constants.GlobalVariables.folderPath, 'skippretest': skipPretest, 'istabularonly': this.isTabularOnly, 'loadinspatialorder' : loadInSpatialOrder,
                        'loadspatialdatawithinsubprocess' : loadspatialdatawithinsubprocess, 'dissolvemupolygon' : isDissolve, 'subfolders' : [subfolders[folder]], 'includeinterpretationsubrules' : includeSubRules
                    }
                    let response = await sendRequest(request)
                    if(!response){
                        const errorfolder = subfolders[folder].replaceAll(" ", "%20")
                        fetch("http://127.0.0.1:8083/tlogger/warning:empty%20response%20for%20import%20candidates%20"+errorfolder)
                        continue
                    }
                    //Response is good
                    if (response.status){
                        successfulFolders.push(subfolders[folder])

                        this.progressDisplayComp.successValue++;
                        this.progressDisplayComp.progressCounterMessage = `${this.progressDisplayComp.successValue} out of ${subfolders.length} imports loaded. ${this.failedCounter} imports failed.`;

                    }
                    //If the import response has a status of false
                    else{
                        let errorData = {"areaname": subfolders[folder], "errormessage": response.errormessage}
                        failedFolders.push(errorData)

                        this.progressDisplayComp.failValue++;
                        this.progressDisplayComp.progressCounterMessage = `${this.progressDisplayComp.successValue} out of ${subfolders.length} imports loaded. ${this.progressDisplayComp.failValue} imports failed.`;
                        this.progressDisplayComp.populateErrorMessage(`${subfolders[folder]} Error Message: ${response.errormessage}`);
                    }
                }
                //Import process stopped
                else{
                    echo('Stopped import')
                    break
                }
            }
            //hack for homePageContainer to show after import
            $("#selectDatabasePage, #homePageContainer").toggle();
            await DatabaseFunctions.selectDatabase(Constants.GlobalVariables.databasePath.slice(0, (-Constants.GlobalVariables.databaseName.length - 1)), Constants.GlobalVariables.databasePath)
            //Navigate the table view to default to the database table
            document.getElementById("databaseNavLink").click()

            if(doGenerateRasters && !stopProgress && this.failedCounter == 0 && !this.isTabularOnly) {
                Constants.GlobalVariables.rootPath = Constants.GlobalVariables.databasePath.match(/^(.*[\\/])/)[1].replace(/\/$/, '')
                this.progressDisplayComp._hideStopButton = true
                // //Default resolution is 10m, 30m for SSURGO template databases that have 300+ imports
                // //Need to change test because user might add 1 SSA to a .gpkg that already has 1000, but resolution would be 10m.

                this.progressDisplayComp.progressText = `Generating raster for ${Constants.GlobalVariables.databaseName}.<br>Elapsed Time will stop when process is complete.`;

                let overrideGridSizeValue = parseInt(document.getElementById("override-grid-size-input").value)
                let resolution = 10
                if (overrideGridSizeValue) {
                    resolution = overrideGridSizeValue
                } else if (this.successCounter > 300) {
                    // have to revisit this successCounter conditional check
                    resolution = 30
                }
                let request = {
                    'request': Constants.generateRastersRequest, 'database': Constants.GlobalVariables.databasePath, 'root' : Constants.GlobalVariables.rootPath, 'rasterresolution' : resolution, 'buildpyramids' : true, 'generateRAT' : true, 'calculatestats' : true, 'deleteexistingrasters' : false
                }
                let response = await sendRequest(request)
                //Response is good
                if (response && response.status){
                    this.progressDisplayComp.progressTitle = "Imported data";
                    this.progressDisplayComp.progressText = "Listed folders successfully imported. Raster successfully generated.";
                    this.progressDisplayComp.progressCounterMessage = `Raster and auxiliary files created in:<br>${Constants.GlobalVariables.rootPath}.`;

                }
                //If the import response has a status of false
                else{
                    success = false;
                    //Not tested prior to 8/30/2024 "demo" version
                    if(response){
                        fetch('http://127.0.0.1:8083/tlogger/warning:'+response['errormessage'])
                    }
                    else{
                        fetch('http://127.0.0.1:8083/tlogger/warning:empty%20response%20for%20raster%20generation')
                    }
                    this.progressDisplayComp.progressTitle = "Raster creation failed.";
                    this.progressDisplayComp.progressText = "Raster creation failed, however the listed folders have successfully been imported.";
                    this.progressDisplayComp.progressCounterMessage = "";
                    this.progressDisplayComp.populateErrorMessage(`<b>Error Message:</b> ${response?.errormessage ? response.errormessage :
                        "An unknown error occured while trying to generate the raster."}`);

                }
                this.progressDisplayComp.stop(successfulFolders, failedFolders, action, success);
            }
            else{

                if(Object.keys(failedFolders).length == subfolders.length){
                    this.progressDisplayComp.progressTitle = "Failed to import all selected areas";
                    this.progressDisplayComp.progressText = "An error occured while importing the selected areas";

                }
                else{
                    this.progressDisplayComp.progressTitle = "Successfully imported SSURGO Data";
                    this.progressDisplayComp.progressText = "Successfully imported selected SSURGO Data";

                }

                this.progressDisplayComp.stop(successfulFolders, failedFolders, action, success);

            }
        }
    }
    /**Iterate through the template config options stored in 'emptyTemplates' & populate Database Type Dropdown menu*/
    populateDatabaseTypeDropdown(){
        let showTextTemplates = document.getElementById('textTemplatesCheckbox').checked
        let templateOptions = document.getElementById('templateTypeDropdown')
        templateOptions.innerHTML = ""
        for (let template in Constants.GlobalVariables.emptyTemplates)
        {
            const option = document.createElement('option')
            if (showTextTemplates) {
                if (Constants.GlobalVariables.emptyTemplates[template].textTemplate == true) {
                    option.value = Constants.GlobalVariables.emptyTemplates[template].path
                    option.ariaLabel = template
                    option.innerHTML = template
                    templateOptions.appendChild(option)
                }
            } else {
                if (Constants.GlobalVariables.emptyTemplates[template].textTemplate == false) {
                    option.value = Constants.GlobalVariables.emptyTemplates[template].path
                    option.ariaLabel = template
                    option.innerHTML = template
                    templateOptions.appendChild(option)
                }
            }
        }
        document.getElementById("toggleCreateNewDBModal").click()
        // Calls displayNewDatabasePath() everytime the "Create New Database" button is clicked
        this.displayNewDatabasePath();
    }
    /**Concatenates the user's directory, database name & extension and then displays it to the user when creating a new DB*/
    async displayNewDatabasePath() {
        // Directory where database will be created
        let userDirectory = updatedValue(databaseTreeViewTable.editablePathId);

        // DB Name
        let createNewDatabaseName = updatedValue('createNewDatabaseName');

        // DB Extension
        let templateValue = document.getElementById('templateTypeDropdown');
        let extension = "";

        //DB Error Message
        let errorMessageElement = document.getElementById("createNewDatabaseErrorMessage")
        errorMessageElement.innerHTML = ""

        if (templateValue != null)
        {
            if (templateValue.options[templateValue.selectedIndex] != undefined)
            {
                let selectedTemplate = templateValue.options[templateValue.selectedIndex].text;
                extension = Constants.GlobalVariables.emptyTemplates[selectedTemplate].suffix;
            }
        }
        //Standardize the file path presented
        userDirectory = userDirectory.split("/")
        userDirectory = userDirectory.join(Constants.osPathSep)
        let folderSuffix = extension.replaceAll(".", "_")
        let databaseRootPath
        // Build out full path & display it to the user. Also sets the databasePath global Variable
        if(userDirectory.endsWith("\\") || userDirectory.endsWith("/")){
            databaseRootPath = `${userDirectory}${createNewDatabaseName}${folderSuffix}`
            var newDatabaseCreationDisplay = `${databaseRootPath}${Constants.osPathSep}${createNewDatabaseName}${extension}`;
        }
        else{
            databaseRootPath = `${userDirectory}${Constants.osPathSep}${createNewDatabaseName}${folderSuffix}`
            var newDatabaseCreationDisplay = `${databaseRootPath}${Constants.osPathSep}${createNewDatabaseName}${extension}`;
        }

        this.allowUserSaveDatabase(databaseRootPath, newDatabaseCreationDisplay)
    }
    async allowUserSaveDatabase(databaseRootPath, databaseDisplayPath){
        let createNewDatabaseLocation = document.getElementById('createNewDatabaseLocation');
        let preventDbCreationContainer = document.getElementById('preventDbCreationContainer');
        let createNewDatabaseName = document.getElementById('createNewDatabaseName').value
        let folderContents
        //Check to see if the folder we are in ends with "_gpkg" or "_sqlite". If true, do not allow the user to save
        let inDatabaseFolder = databaseRootPath.split("\\").slice(-2, -1).toString()
        inDatabaseFolder = inDatabaseFolder.includes("_gpkg") || inDatabaseFolder.includes("_sqlite")
        //If we are in a _gpkg or _sqlite folder or if the database name is blank, we do not need to send other checks.
        if(!inDatabaseFolder || createNewDatabaseName == ""){
            var goodPath = await FolderNavigation.continuePathNavigation(databaseTreeViewTableId, databaseRootPath.split(/[\/\\]+/).slice(0, -1).join("/"), false, "", true)
            if(!goodPath){
                return
            }
            let folderContentsRequest = {'request': getFolderTreeRequest, 'path': databaseRootPath, 'folderpattern' : `.*.*`, 'ignorefoldercase': true,
            'filepattern' : `.*.*`, 'ignorefilecase': true, 'showfiles': true, 'maxdepth': 1}
            folderContents = await fetch(url, {
                method : 'POST',
                headers: {'Content-Type' : 'application/json'},
                body: JSON.stringify(folderContentsRequest)}
            ).then(response => response.json()
            ).then(function(response){return response})
        }
        preventDbCreationContainer.setAttribute('style', 'display: none') //Reset hide display preventDbCreationContainer
        if(inDatabaseFolder || createNewDatabaseName == "" || !goodPath || folderContents.nodes ) { //Database already exists or folder contains data
            createNewDatabaseLocation.innerHTML = databaseDisplayPath;
            createNewDatabaseLocation.setAttribute('style', 'color: #E90000; font-weight: bold;') //Change text to red & bold to pass 508
            preventDbCreationContainer.setAttribute('style', 'display: block') //Display preventDbCreationContainer
        }
        else { //The folder doesnt contain any data and the database does not exist.
            createNewDatabaseLocation.innerHTML = databaseDisplayPath;
            createNewDatabaseLocation.setAttribute('style', 'color: #000000; font-weight: normal;') //Change text to black
        }
        //Disable "Save Button" the database name is empty, the database already exists, or the folder contains other data
        if(inDatabaseFolder || createNewDatabaseName == "" || !goodPath || folderContents.nodes != undefined){
            this.createNewDbBtn.disabled = true
            return false
        }
        else{
            this.createNewDbBtn.disabled = false
            return true
        }
    }

    /**A method that checks if the user is trying to import duplicate areasymbols. It takes a list of import candidates and checks it against duplicateSSAs */
    checkForDuplicateSSA(importCandidates){
        let modalBody = document.getElementById("duplicateSSAModalMessage")
        modalBody.innerHTML = ""
        for(const i in Object.keys(duplicateSSAs)){
            let areaSymbol = Object.keys(duplicateSSAs)[i]
            let duplicateSSAFolder = Object.values(duplicateSSAs)[i]
            let duplicateList = importCandidates.filter(function(e) {
                return duplicateSSAFolder.includes(e)
            })
            if(duplicateList.length > 1){
                modalBody.innerHTML = `<p>The areasymbol <b>${areaSymbol}</b> is found in the following selected folders: <b>${duplicateList.join(", ")}</b>.</p>`
            }
        }
        if(modalBody.innerHTML != ""){
            document.getElementById('duplicateSSABtn').click()
            return true
        }
        else{
            return false
        }
    }

    static getDatabaseNameFromPath(path){
        let databaseName = path.split('/')
        databaseName = databaseName[databaseName.length-1]
        return databaseName
    }

    static setDatabaseName(path){
        const databaseName = DatabaseFunctions.getDatabaseNameFromPath(path)
        $("#selectedDatabaseNameLeftPane").text(databaseName)
        $("#selectDatabasePage, #homePageContainer").toggle();
        //USWDS takes the title attribute, removes it, and takes the value to created the tooltip.
        //To update the tooltip, we must select it directly. This updates the tooltip path with the selected database path using the OS path separator.
        $("#getUserDatabaseModal>span:first-of-type>span").text(osPathSep == "\\" ? path.replaceAll("/", "\\") : path)
        $("#selectDatabaseBrowseBtn").focus()
        document.getElementById("selectedFolderNameBrowseBtn").disabled = false
    }

    async checkForDifferentDataSource(subfolders){
        let dataSourceItems = {}
        let continueImport
        for(let idx in importTable.data) {
            let folderName = importTable.data[idx].childfoldername
            let dataSource = importTable.data[idx].datasource
            if(subfolders.includes(folderName)) {
                if(dataSource in dataSourceItems) {
                    dataSourceItems[dataSource] += 1
                } else {
                    dataSourceItems[dataSource] = 1
                }
            }
        }

        let dbTableSources = databaseTable.dbStatus
        let selectedDataSources = Object.keys(dataSourceItems)
        if(selectedDataSources.length == 1) {
            if(selectedDataSources[0] == dbTableSources || dbTableSources == 'EMPTY') {
                return true
            }
        }
        document.getElementById('differentDataSourceBtn').click()
        let modalBody = document.getElementById("differentDataSourceModalMessage")
        modalBody.innerHTML = 'Both SSURGO and STATSGO2 data will be in the database if imported. Having both soil data products can lead to overlapping data which may cause errors. If this is intended, you can proceed. To avoid the possibility of overlapping data, it is recommended to store different data types in separate databases.'
        continueImport = await DatabaseFunctions.awaitUserInput("cancelDiffDataImport", "continueDiffDataImport")
        document.getElementById('closeDifferentDataSourceModalBtn').click()
        return continueImport
    }

    async  checkForExistingSSA(){
        let existingCheckboxItems = []
        let continueImport
        for(let checkbox in importTable.selectedCheckboxes){
            if(document.getElementById(`importCheckbox${importTable.selectedCheckboxes[checkbox]}`).parentNode.parentNode.children.item(6).innerText != ""){
                existingCheckboxItems.push(importTable.selectedCheckboxes[checkbox])
            }
        }

        if(existingCheckboxItems.length > 0){
            document.getElementById('existingSSABtn').click()
            let modalBody = document.getElementById("existingSSAModalMessage")
            if(existingCheckboxItems.length > 1){
                modalBody.innerHTML = `These folders contain areasymbol(s) that are already in the database: ${existingCheckboxItems.join(", ")}.`
            }
            else{
                modalBody.innerHTML = `This folder contains areasymbol(s) that are already in the database: ${existingCheckboxItems}.`
            }
            continueImport = await DatabaseFunctions.awaitUserInput("cancelExistingImport", "continueExistingImport")
            return continueImport
        }
        return true
    }
    /**Create a promise that listens for a button click on two buttons */
    static async awaitUserInput(cancelButtonId, continueButtonId){
        let cancelButton = document.getElementById(cancelButtonId)
        let continueButton = document.getElementById(continueButtonId)
        function buildPromise(){
            let decisionMade = new Promise((resolve) => {
                continueButton.addEventListener("click", function(){
                    resolve(true)
                })
                cancelButton.addEventListener("click", function(){
                    resolve(false)
                })
            })
            return decisionMade
        }
        let promise = buildPromise()
        let promiseResult = await promise
        return promiseResult
    }

    static async selectDatabase(cookieRoot,  path){
        document.getElementById("deleteBtn").disabled = true //disable the delete button after selecting a database
        $("#sdvSelectMessage").html("<strong>Please select a rating to perform aggregation.</strong>")
        BrowserStorageFunctions.setLocalStorage(Constants.databaseTableRequest, cookieRoot)
        Constants.GlobalVariables.databasePath = path
        Constants.GlobalVariables.databaseName = DatabaseFunctions.getDatabaseNameFromPath(path)
        let data = {'request' : Constants.databaseTableRequest, 'database' : Constants.GlobalVariables.databasePath, 'wheretext' : ""}
        let pathCheck = await FolderNavigation.doesPathExist(path)
        if(pathCheck["failedfolders"].length != 0){
            document.getElementById('missingObjectModalBtn').click()
            document.getElementById("closeMissingObjectModal").addEventListener("click", function(e) {
                FolderNavigation.executeFolderTreeRequest(databaseTable.tableId, cookieRoot, true, undefined, true)
            })
            document.getElementById("closeMissingObjectModalBtn").addEventListener("click", function(e) {
                FolderNavigation.executeFolderTreeRequest(databaseTable.tableId, cookieRoot, true, undefined, false)
            })
            document.getElementById('missingObjectModal').addEventListener('click', function(e) {
                if(e.target.className == 'usa-modal-overlay') {
                    document.getElementById("closeMissingObjectModalBtn").click()
                }
            })
        }
        else{
            let response = await sendRequest(data)

            databaseTable.totalRows = Object.keys(response.records).length
            Object.keys(response.records).length > 0 ?
                $("#importPromptMessage").text("To import more data into your database, please choose one of the options below.") :
                $("#importPromptMessage").text("We have detected that you have selected an empty database. Please choose one of the options below to add data to your database.");
            databaseTable.data = response.records
            databaseTable.dbStatus = response.dbstatus
            RasterFunctions.databaseData = databaseTable.data
            DatabaseFunctions.setDatabaseName(Constants.GlobalVariables.databasePath)
            RasterFunctions.fullDatabasePath = Constants.GlobalVariables.databasePath
            RasterFunctions.databaseName = Constants.GlobalVariables.databaseName
        }
           DatabaseFunctions.buildDatabaseTable()
            document.getElementById('emptyDatabaseGrayIcon').setAttribute('style', 'display: none')
            //if Feature Flag is enabled, then check if data is stale
            if (Constants.enableSsaVersionCheck) {
                databaseTable.displaySsaDiscrepencyNotifications()
            }
            // If folderPath exists (meaning a local SSURGO Data Folder has been selected), we need to call selectSSAParentFolder() so the Import SSURGO
            // Data table gets rebuilt based off the data in the newly selected database AND pre-tests are re-executed.
            if (folderPath != null) {
                FolderNavigation.selectSSAParentFolder(folderPath)
            }
            SDVFunctions.getSDVAttributesByFolder() //This function executes the request to populate SdvFolders list everytime a database is selected
    }
    /**Creates a new template database at the location the user picks*/
    async createNewTemplateDatabase(template, destinationFolder, dbName, overwrite = overwriteChecked) {
        let templateValue = document.getElementById(template);
        let selectedTemplate = templateValue.options[templateValue.selectedIndex].text;
        let extension = Constants.GlobalVariables.emptyTemplates[selectedTemplate].suffix;
        let folderPathSuffix = extension.replaceAll(".", "_")
        let dbNameValue = document.getElementById(dbName).value;
        let destinationFolderValue = `${document.getElementById(destinationFolder).value}/${dbNameValue}${folderPathSuffix}`;
        let errorMessageElement = document.getElementById("createNewDatabaseErrorMessage")

        destinationFolderValue = destinationFolderValue.replaceAll("\\", "/") //Send folder path using / to prevent errors on the python side
        DatabaseFunctions.databasePath = destinationFolderValue + "/" + dbNameValue + extension; //set the global databasePath variable
        let allowUserToSave = await this.allowUserSaveDatabase(destinationFolderValue, `${destinationFolderValue.replaceAll("/", Constants.osPathSep)}${Constants.osPathSep}${dbNameValue}${extension}`)
        if(allowUserToSave){
            BrowserStorageFunctions.setLocalStorage(Constants.databaseTableRequest, destinationFolderValue)

            var createNewDatabase = {'request' : Constants.copyTemplateFileRequest, 'templatename' : selectedTemplate, 'folder' : destinationFolderValue,
                'filename' : dbNameValue, 'overwrite' : overwrite}
            let response = await sendRequest(createNewDatabase) // Creates new Database
            //Check status of response.
            if (response && response.status) {
                DatabaseFunctions.selectDatabase(destinationFolderValue, DatabaseFunctions.databasePath) // Sets newly created database as the Selected Database
                if(document.getElementById("createNewDatabaseModal").classList.contains("is-visible")){
                    document.getElementById("toggleCreateNewDBModal").click()
                }
            }
            //Populate error message on createNewDatabaseModal
            else{
                errorMessageElement.innerHTML = ""
                let i = document.createElement("i")
                i.innerText = response && response.errormessage ? response.errormessage.replaceAll("/", "\\") : "Unknown error was experienced. Please try again."
                errorMessageElement.appendChild(i)
            }
        }
    }

    static buildDatabaseTable(){
        let data = databaseTable.sortDBTableData()
        //Default back to the Database table when selecting a preexisting database with data.
        if(data != undefined && Object.keys(data).length > 0){
            $("#databaseNavLink").click()
        }
        else{
            $("#importNavLink").click()
        }
        databaseTable.buildTable()
        document.getElementById("databaseRecordCounter").innerHTML = `${databaseTable.selectedCheckboxes.length} out of ${databaseTable.totalRows} selected`
        databaseTable.buildCheckboxTableHeader()
        let tableBody = document.createElement('tbody')
        tableBody.setAttribute('id', 'databaseTableBody')
        let table = document.getElementById(databaseTable.tableId)
        table.appendChild(tableBody)
        for(const subData in data){
            const rowData = data[subData]
            let row = databaseTable.setSelectCheckbox(true, tableBody, subData, rowData)
            row.setAttribute("rowspan", "1")
            row.setAttribute("scope", "rowgroup")
            tableBody.appendChild(row)
            // select rows in table
            row.addEventListener("click", function(e) { databaseTable.shiftRowSelect(e) })/*function(e) {
                const allDatabaseTableRows = document.querySelectorAll('#databaseTable tbody .dataCheckbox')
                if(e.shiftKey) {
                    let currRowIdxDB
                    if(e.target.type == 'checkbox' || e.target.matches('.usa-checkbox__label')) {
                        // if checkbox specifically is targeted (keyboard access)
                        currRowIdxDB = $(e.target.parentElement.parentElement).index()
                    } else {
                        // anywhere in row is clicked
                        currRowIdxDB = $(e.target.parentElement).index()
                    }
                    databaseTable.multiRowSelect(e, allDatabaseTableRows, this.prevSelRowIdxDB, currRowIdxDB)
                }
                // Select checkbox when targeted (keyboard access) - set prevSelRowIdxImport (starting index)
                else if(e.target.type == 'checkbox') {
                    this.prevSelRowIdxDB = $(e.target.parentElement.parentElement).index()
                }
                // Select checkbox when checkbox cell is clicked - set prevSelRowIdxImport (starting index)
                else if(e.target.matches('.usa-checkbox__label')) {
                    this.prevSelRowIdxDB = $(e.target.parentElement.parentElement).index()
                    $(allDatabaseTableRows[this.prevSelRowIdxDB]).trigger('click')
                }
                // Select checkbox on click anywhere in the row - set prevSelRowIdxImport (starting index)
                else if(e.target.type !== 'checkbox') {
                    this.prevSelRowIdxDB = $(e.target.parentElement).index()
                    $(allDatabaseTableRows[this.prevSelRowIdxDB]).trigger('click')
                }
            })*/
            let col = document.createElement('th')
            col.setAttribute("scope", "row")
            row.appendChild(col)
            let colText = document.createTextNode(subData)
            col.appendChild(colText)
            for(const cell in rowData){
                if(cell == 'saversion'){
                    continue;
                }

                let cellValue = rowData[cell]
                let col = document.createElement('td')
                row.appendChild(col)
                if(cell == "saverest"){
                    cellValue = formatDate(cellValue)
                }
                let colText = document.createTextNode(cellValue)
                if(cell != 'istabularonly'){
                    col.appendChild(colText)
                }
                //Add checkmark if SSA is tabular only
                else if(cell == "istabularonly" && rowData[cell] != false){
                    let img = document.createElement("img")
                    img.setAttribute("aria-label", "is tabular only")
                    img.setAttribute("src", "/static/images/checkmarkFilled.svg")
                    img.setAttribute("class", "filter-blue")
                    col.appendChild(img)
                    col.setAttribute('value', 'true')
                }
                else if(cell == "istabularonly" && rowData[cell] == false){
                    col.setAttribute('value', 'false')
                }
            }
        }
    }

    // Gets the Database Template Catalog from the config file by executing the 'getTemplateCatalog' request
    async getDatabaseTemplateCatalog() {
        const templateCatalogRequest = {'request' : Constants.getTemplateCatalogRequest}
        const response = await sendRequest(templateCatalogRequest)
        Constants.GlobalVariables.emptyTemplates = response["emptytemplates"]
        this.createNewDbBtn.addEventListener("click", this.populateDatabaseTypeDropdown.bind(this))
    }

    static async deleteDatabaseWarning(){
    let continueImport
    if(databaseTable.selectedCheckboxes.length == databaseTable.totalRows){
        document.getElementById('deleteWarningModalBtn').click()
        let modalBody = document.getElementById("deleteDatabaseMessage")
        modalBody.innerHTML = "You are getting ready to delete all of the Area Symbols in your database: " + Constants.GlobalVariables.databaseName
        continueImport = await DatabaseFunctions.awaitUserInput("cancelDelete", "continueDelete")
        return continueImport
    }
    return true
}

    setupListeners(){
        document.getElementById("deleteBtn").addEventListener("click", ()=>{
            this.deleteCandidates()
        })
        document.getElementById("importBtn").addEventListener("click", ()=>{
            this.importCandidates()
        })
    }

}
