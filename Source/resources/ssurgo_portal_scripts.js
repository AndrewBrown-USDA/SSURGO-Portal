/**The following lines are interim modifications to allow for CommonJS to consume the modules
 * In the future, this file should also be converted to ES modules and this logic can be removed
 */
let DownloaderFunctions = null
let BrowserStorage = null
let SDA_POSTREST_URL = null
let osPathSep = null
let RasterFunctions = null
let DatabaseFunctions = null
let Table = null
let CheckboxTable = null
let TreeViewTable = null
let databaseTreeViewTable = null
let importTreeViewTable = null
let downloadTreeViewTable = null
let importTable = null
let databaseTable = null
let ImportActivities = null
let SDVFunctions = null
let FolderNavigation = null
async function initializeModules(){
    try{
        BrowserStorage = (await import("/static/SubComponents/JsComponents/BrowserStorageFunctions.mjs")).default
        SDA_POSTREST_URL =  BrowserStorage.getUrlCookie("sdaPostRestUrl")
        osPathSep = BrowserStorage.getOsPathSep()
        const myTableClass = (await import("/static/SubComponents/JsComponents/Tables/Table.mjs")).default
        Table = myTableClass
        const myCheckboxClass = (await import("/static/SubComponents/JsComponents/Tables/CheckboxTable.mjs")).default
        CheckboxTable = myCheckboxClass
        const myTreeClass = (await import("/static/SubComponents/JsComponents/Tables/TreeViewTable.mjs")).default
        TreeViewTable = myTreeClass
        const myDownloaderFunctions = (await import("/static/SubComponents/JsComponents/DownloaderFunctions.mjs")).default
        DownloaderFunctions = new myDownloaderFunctions(SDA_POSTREST_URL)
        RasterFunctions = (await import("/static/SubComponents/JsComponents/RasterFunctions.mjs")).default
        const myDatabaseFunctions = (await import("/static/SubComponents/JsComponents/DatabaseFunctions.mjs")).default
        DatabaseFunctions = new myDatabaseFunctions()
        const myImportActivities = (await import("/static/SubComponents/JsComponents/ImportActivities.mjs")).default
        ImportActivities = new myImportActivities()
        const mySDVFunctions = (await import("/static/SubComponents/JsComponents/SDVFunctions.mjs")).default
        SDVFunctions = mySDVFunctions
        const myFolderNavigation = (await import("/static/SubComponents/JsComponents/FolderNavigation.mjs")).default
        FolderNavigation = myFolderNavigation
    }
    catch(error){
        echo("Failed to initialize modules: " + error)
    }
}
// If running in a test environment, allow global mocks to populate module-scoped variables
try{
    if(typeof globalThis !== 'undefined'){
        DownloaderFunctions = DownloaderFunctions || globalThis.DownloaderFunctions || null
        BrowserStorage = BrowserStorage || globalThis.BrowserStorage || null
        RasterFunctions = RasterFunctions || globalThis.RasterFunctions || null
        DatabaseFunctions = DatabaseFunctions || globalThis.DatabaseFunctions || null
        Table = Table || globalThis.Table || null
        CheckboxTable = CheckboxTable || globalThis.CheckboxTable || null
        TreeViewTable = TreeViewTable || globalThis.TreeViewTable || null
        ImportActivities = ImportActivities || globalThis.ImportActivities || null
        FolderNavigation = FolderNavigation || globalThis.FolderNavigation || null
    }
}
catch(e){/* ignore in non-test env */}
// Resolves once initializeModules() and table setup have finished, so window.onload can wait for them.
let modulesReady = Promise.resolve()
// bootstrap: load modules then create global instances
// Run initialization unless tests explicitly disable it
if(!(typeof globalThis !== 'undefined' && globalThis.__TEST_NO_INIT)){
    modulesReady = (async function init(){
        try{
            await initializeModules();
        }
        catch(e){
            echo('initializeModules failed: ' + e)
        }

        // Only instantiate tables if constructors are available (skip when running in test env)
        if (typeof TreeViewTable === 'function' && typeof CheckboxTable === 'function'){
            try{
                // Tree view tables (attach to window so they are globally accessible)
                databaseTreeViewTable = new TreeViewTable(
                    databaseTreeViewTableId,
                    databaseTreeViewHeaders,
                    [],
                    "databaseTreeViewTableContainer",
                    "databaseTextBox",
                    "clickablePathOL",
                    "databaseSearchText",
                    true,
                    databaseTreeViewTableCaption
                )

                importTreeViewTable = new TreeViewTable(
                    importTreeViewTableId,
                    ssurgoTreeViewHeaders,
                    [],
                    "importTreeViewTableContainer",
                    "ssaTextBox",
                    "ssaClickablePathOL",
                    "ssaSearchTextbox",
                    false,
                    importTreeViewTableCaption
                )

                downloadTreeViewTable = new TreeViewTable(
                    downloadTreeViewTableId,
                    downloadTreeViewHeaders,
                    [],
                    "downloadTreeViewTableContainer",
                    "downloadTextBox",
                    "downloadClickablePathContainer",
                    "downloadSearchTextbox",
                    false,
                    downloadTreeViewTableCaption
                )

                // Checkbox tables
                importTable = new CheckboxTable(
                    importTableId,
                    importTableHeaders,
                    [],
                    importTableContainer,
                    'selectDeselectAllSSA',
                    'Select Folder',
                    'Select All Folders',
                    document.getElementById('importBtn'),
                    'importCheckbox',
                    'folderCheckbox customCheckbox',
                    'folderRecordCounter',
                    importTableCaption,
                    '',
                    '',
                    '',
                    '',
                    []
                )

                databaseTable = new CheckboxTable(
                    dbTableId,
                    dbTableHeaders,
                    [],
                    dbTableContainer,
                    'selectDeselectAllDatabase',
                    'Select Database Inventory',
                    'Select All Database Inventory',
                    document.getElementById('deleteBtn'),
                    'deleteCheckbox',
                    'dataCheckbox customCheckbox',
                    'databaseRecordCounter',
                    dbTableCaption,
                    'toggleDbOutdatedSsaInfoDiv',
                    'outdatedDbSsaInfoText',
                    'toggleDbNonExistingSsaInfoDiv',
                    'nonExistingDbSsaInfoText',
                    []
                )
            }
            catch(err){
                echo('Table instantiation skipped due to error: ' + err)
            }
        }
        else{
            echo('Table constructors not available; skipping instantiation (likely test environment)')
        }
    })();
}
else{
    // When tests set __TEST_NO_INIT, do not auto-run init; this makes requiring the module safe for tests.
}

//Feature flags
const showSdvResultsFlag = false;
const enableShapefileDownload = false;
const enableSsaVersionCheck = true;

const url = 'http://127.0.0.1:8083/SSURGOPortalUI'
const fileCheckUrl = 'http://127.0.0.1:8083/fileExists'
//Database Inventory Table Constants
const dbTableId = 'databaseTable'
const dbTableContainer = 'dbTableContainer'
const dbTableCaption = 'SSURGO Data in Database Table'
//Name of columns and their onclick events
const dbTableHeaders = {
    'Area Symbol' : ["sortTable(1, 'databaseTableBody', true, 'text')", "Area Symbol of SSURGO in database"],
    'Area Name' : ["sortTable(2, 'databaseTableBody', true, 'text')", "Area Name of SSURGO in database"],
    'SSURGO Version Date' : ["sortTable(3, 'databaseTableBody',true, 'date')", "Version date for \r SSURGO data \r in database"],
    'Tabular Only' : ["sortTable(4, 'databaseTableBody', true, 'tabularOnly')", "Indicates \r that only \r tabular data \r exists for \r area symbol"]
}
//SSA Inventory Table Constants
const importTableId = 'importTable'
const importTableContainer = 'importTableContainer'
const importTableCaption = 'Import SSURGO Data'

//Name of columns and their onclick events
const importTableHeaders = {
    'Folder Name' : [`sortTable(1, '${importTableId}', true, 'text', 'tbody')`, "Name of folder containing SSURGO data"],
    'Area Symbol' : [`sortTable(2, '${importTableId}', true, 'text', 'tbody')`, "Area Symbol of SSURGO in the folder"],
    'Area Name' : [`sortTable(3, '${importTableId}', true, 'text', 'tbody')`, "Area Name of SSURGO in the folder"],
    'Folder SSURGO Version Date' : [`sortTable(4, '${importTableId}', true, 'date', 'tbody')`, "Version date of SSURGO data in folder"],
    'Exists in Database' : [`sortTable(5, '${importTableId}', true, 'versionCheck', 'tbody')`, "Indicates SSURGO area \r symbol in folder already \r exists in database"],
    'Database SSURGO Version Date' : [`sortTable(6, '${importTableId}', true, 'date', 'tbody')`, "Version date \r for SSURGO \r data in \r database"]
}
//Constants to determine which part of the page is being populated by the folder tree
    //If modified the html will also have to follow suit in places where correlated javascript methods are called I.E. executeFolderTreeRequest and initializeTreeView
const openDatabaseLocation = 'openDatabaseLocation'
const databaseTreeViewTableId = 'databaseTreeViewTable'
const databaseTreeViewTableCaption = 'Select or Create a Database'
const importTreeViewTableId = 'importTreeViewTable'
const importTreeViewTableCaption = 'Select Folder of SSURGO Data'
const downloadTreeViewTableId = 'downloadTreeViewTable'
const downloadTreeViewTableCaption = 'Select Download Folder for SSURGO Data'
const ssaFolderLocation = 'ssaFolderLocation'
//Name of columns and their onclick events
const databaseTreeViewHeaders = {
    'Name' : "doubleSort(0, 'databaseTreeViewTableFolderSection', 'databaseTreeViewTableFileSection', 'text')",
    'Date modified' : "doubleSort(1, 'databaseTreeViewTableFolderSection', 'databaseTreeViewTableFileSection', 'date')",
    'Type' : "sortTable(2, 'databaseTreeViewTableFileSection', false, 'text')",
    'Size' : "sortTable(3, 'databaseTreeViewTableFileSection', false, 'fileSize')"}

const ssurgoTreeViewHeaders = {
    'Name' : "sortTable(0, 'importTreeViewTableFolderSection', false, 'text')",
    'Date modified' : "sortTable(1, 'importTreeViewTableFolderSection', false, 'date')"
}

const downloadTreeViewHeaders = {
    'Name' : "sortTable(0, 'downloadTreeViewTableFolderSection', false, 'text')",
    'Date modified' : "sortTable(1, 'downloadTreeViewTableFolderSection', false, 'date')"
}
const ratingTableHeaders = {
    'Area Symbol' :             "sortRating('areasymbol')"//[`sortTable(0, 'ratingTbody', false, 'text')`]// , 'Sort Area Symbol'
    ,'Map Unit Symbol' :        [`sortTable(1, 'ratingTbody', false, 'text')`]// , 'Sort Map Unit Symbol'
    ,'Map Unit Name' :          [`sortTable(2, 'ratingTbody', false, 'text')`]// , 'Sort Map Unit Name'
    ,'Rating' :                 "sortRating('rating')"//[`sortTable(3, 'ratingTbody', false, 'text')`]// , 'Sort Rating' //Need to configure logic for setting the rating sorting.
    ,'Percent of Map Unit' :    [`sortTable(4, 'ratingTbody', false, 'fileSize')`]// , 'Sort Percent of Map Unit'
}
//Constants for requests going to Data Loader
const databaseTableRequest = 'getdatabaseinventory'
const createTemplateDatabaseRequest = 'createTemplateDatabase'
const copyTemplateFileRequest = 'copytemplatefile'
const deleteAreaSymbolRequest = 'deleteareasymbols'
const getFolderTreeRequest = 'getfoldertree'
const pretestImportCandidatesRequest = 'pretestimportcandidates'
const importCandidatesRequest = 'importcandidates'
const generateRastersRequest = 'generaterasters'
const getTemplateCatalogRequest = 'gettemplatecatalog'
const getSDVAttributesByFolderRequest = 'getsdvattributesbyfolder'
const getSDVRatingOptions = 'getsdvratingoptions'
const generateAggregationRequest = 'generateaggregation'
const bulkSSADownload = 'bulkssadownload'


//Variables for paths
var folderPath
var databaseName
var requestLocation
//Variables for flags
var stopProgress = false
var rootPath
var overwriteChecked = false
var duplicateSSAs = {}
var aggregationRuleResponse

function setDatabaseNameAndPath(name, path, databasefunctions = DatabaseFunctions, rasterfunctions = RasterFunctions){
    rasterfunctions.fullDatabasePath = path
    rasterfunctions.databaseName = name
}
/**Main function for communicating with the server*/
async function sendData(data){
    //first we send the data for the server and wait
    let request = data.request
    let returnedResponse
    //Without a timeout set in code, browsers will enforce their own server request timeouts (bahavoir isn't consistent, though)
    //This code sets a timeout limit that is hopefully larger than what any process may need to complete.
    const controller = new AbortController();
    const timeoutID = setTimeout(() => controller.abort(), 200000000); //in milliseconds (~55.5 hours)
    await fetch(url, {
        method : 'POST',
        headers: {'Content-Type' : 'application/json'},
        body: JSON.stringify(data),
        signal: controller.signal},
    ).catch(function(err){
        if (err.name === 'AbortError') {
            fetch('http://127.0.0.1:8083/tlogger/warning'+'Fetch request timed out')
        }
        fetch('http://127.0.0.1:8083/tlogger/warning'+err)
        //The message in the Modal below only covers one error scenario. Other error Modals are needed.
        $('#serverClosedModal').modal("show")
    })
    //then we make sure the response is in JSON and make a JSON object
    .then(response =>response.json())
    //Then we handle the data
    .then(async function(response){
        try{
            if(request == createTemplateDatabaseRequest){
                DatabaseFunctions.databasePath = response.path
                promptUsersToImport()
            }
            else if(request == copyTemplateFileRequest){
                returnedResponse = response
                //Update the database tree view when creating a new database
                FolderNavigation.executeFolderTreeRequest(databaseTreeViewTable.tableId, rootPath, true)
            }
            else if(request == importCandidatesRequest){
                returnedResponse = response
            }
            else if(request == generateRastersRequest){
                returnedResponse = response
            }
            else if(request == deleteAreaSymbolRequest){
                returnedResponse = response
            }
            else if(request == bulkSSADownload){
                returnedResponse = response
            }
            else if (request == getSDVAttributesByFolderRequest) {
                returnedResponse = response
            }
            else if (request == getSDVRatingOptions) {
                returnedResponse = response
            }
            else if (request == generateAggregationRequest){
                returnedResponse = response
            }
            else if (request == 'getstatus'){
                echo(response)
            }
            else{
                console.log("Unknown request: " + response.request.request)
            }
        }
        catch(error){
            echo(error)
            logJavaScriptError(error.stack)
        }
        // Need to implement logic here to dictate if a dbtable is being created or a folder table is being created
        //buildTable(data.databaseItems, 'databaseTable')
    })//TODO: This would be a great place to implement error handling and present a message to the users
    //If we are expecting to return an item, return it.
    if(returnedResponse != null){
        return(returnedResponse)
    }
    clearTimeout(timeoutID)
}


/**Send JavaScript errors to the data loader to place in the log file.*/
function logJavaScriptError(eventStack){
    console.error("JavaScript Error: " + eventStack)
    fetch(url, {
        method: 'POST',
        headers: {'Content-Type' : 'application/json'},
        body: JSON.stringify({
            'request': 'logjavascripterror',
            'eventStack': eventStack
        })
    }).catch((error) => {
        console.error("Error:", error)
        echo("Unable to connect to server.")
    })
}

async function landingPageInitializeTreeView(isCreate){
    let promise = databaseTreeViewTable.initializeTreeView('databaseTreeViewTable', 'getdatabaseinventory')
    $("#homePageContainer, #landingPageContainer").hide()
    $("#selectDatabasePage").show()
    if(isCreate == true){
        $(".createDatabaseDisplay").show()
        $("#selectDatabasePageLabel").text('Create database')
    }
    else{
        $(".createDatabaseDisplay").hide()
        $("#selectDatabasePageLabel").text('Select database')
    }
    $("#selectDatabasePageBackBtn").focus()
    $('#selectDatabasePageBackBtn').attr('lastView', 'landingPageContainer')
    await promise

    document.getElementById("ssaselector").addEventListener("onssadelete", DownloaderFunctions.ssaDelete);
}

function navigateBackToLandingPage(focusElementId){
    $('#homePageContainer').show()
    $('#landingPageContainer, #downloadPageContainer').hide()
    $(`#${focusElementId}`).focus()
}

/**Build the limitNavigaiton select options */
function selectLimitNavigationOptions(limitNavigationChoice){
    let enabledOption = document.getElementById("enableFolderLimit")
    let disabledOption = document.getElementById("disableFolderLimit")

    if(limitNavigationChoice){
        enabledOption.setAttribute("selected", "selected")
        disabledOption.removeAttribute("selected")
        document.getElementById("folderNavDescription").innerText = "SSURGO Portal will help you find the right folder by preventing you from navigating too far."
    }
    else{
        disabledOption.setAttribute("selected", "selected")
        enabledOption.removeAttribute("selected")
        document.getElementById("folderNavDescription").innerHTML = ""
    }
}

/**Gets the updated value of a element. {I.E. user types in a textbox}*/
function updatedValue(elementId){
    return document.getElementById(elementId).value
}


async function selectDownloadParentFolder(path) {
    document.getElementById('selectedDownloadFolderName').value = path;
}

    /**This class contains all of the import related activities.
     * TODO: Gather all of the import related activities, place it within this class, and put the class in a separate file.
     */



//Display the "Refresh" button next to the Import SSURGO Data Tab when it's clicked AND the folderPath (SSURGO Data folder) has been set
$("#importNavLink").click(function(){
    if(folderPath) {
        document.getElementById("refreshBtn").setAttribute("style", "display: block")
    }
})

/************************************************************END TREE VIEW METHODS ********************************* */

/**Resets the pretest error collapse button */
function setErrorToggleDisplay(){
    let errorDiv = document.getElementById('toggleErrorText')
    //Prevent duplication while keeping the img
    if(errorDiv.lastChild.tagName == 'P'){
        errorDiv.lastElementChild.remove()
    }
    let p = document.createElement('p')
    Object.assign(p, {
        classList: 'usa-alert__text',
        innerHTML: `${importTable.errorFolders} folders have errors. Files inside these folders do not match the structure needed to import. Click this message to view.`,
    })
    errorDiv.appendChild(p)
}

function setDuplicateToggleDisplay(){
    let duplicateDiv = document.getElementById('toggleDuplicateText')
    if(duplicateDiv.lastChild.tagName == "P"){
        duplicateDiv.lastElementChild.remove()
    }
    let p = document.createElement('p')
    Object.assign(p, {
        classList: 'usa-alert__text',
        innerHTML: `${Object.keys(duplicateSSAs).length} area symbol(s) are found in multiple folders. Click this message to view.`,
    })
    duplicateDiv.appendChild(p)
}

/**Creates the error message for folders that fail pretest */
function populateErrorMessage(rowData, isPretest) {
    let errorMessage = rowData["errormessage"].replaceAll("/", "\\")
    let alertMessage, errorDiv, progressErrorDiv
    if(isPretest) {
        alertMessage = `${rowData["childfoldername"]}: <b>Error Message:</b> ${errorMessage}`
        errorDiv = document.getElementById('errorDiv')
        populateAlertBtnAccordions("warning", alertMessage, errorDiv)
    } else {
        // progress error button accordion
        alertMessage = `${rowData["areaname"]} <b>Error Message:</b> ${errorMessage}`
        progressErrorDiv = document.getElementById("progressErrorDiv")
        populateAlertBtnAccordions("error", alertMessage, progressErrorDiv)
    }

    //button will be implemented at a later time
    /*
        let btn = document.createElement('button')
        btn.setAttribute('class', 'errorButton')
        btn.setAttribute('id', `errorButton${rowData['childfoldername']}`)
        btn.innerHTML = "How to fix the problem?"
        div.appendChild(btn)
    */
}

function populateAlertBtnAccordions(alertType, alertMessage, parentElement) {
    //define elements
    let alertDiv = document.createElement('div')
    Object.assign(alertDiv, {
        classList: `usa-alert usa-alert--${alertType} usa-alert--slim`,
    })

    let alertBodyDiv = document.createElement('div')
    Object.assign(alertBodyDiv, {
        classList: 'usa-alert__body',
    })

    let alertText = document.createElement('p')
    Object.assign(alertText, {
        classList: 'usa-alert__text',
    })
    alertText.innerHTML = alertMessage

    //Append children
    alertBodyDiv.appendChild(alertText)
    alertDiv.appendChild(alertBodyDiv)
    parentElement.appendChild(alertDiv)
}

/*******************************Sort Logic******************************************/

function sortDateLogic(xDate, yDate, isAscending){
    let xdate = new Date(Date.parse(xDate))
    let ydate = new Date(Date.parse(yDate))
    if(isAscending){
        if((!dateIsValid(xdate) && dateIsValid(ydate)) || (xdate > ydate)){
            return true
        }
        else{
            return false
        }
    }
    else{
        if((dateIsValid(xdate) && !dateIsValid(ydate)) || (xdate < ydate)){
            return true
        }
        else{
            return false
        }
    }
}

function dateIsValid(date){
    return date instanceof Date && !isNaN(date)
}

function doubleSort(n, target1, target2, sortLogic){
    sortTable(n, target1, false, sortLogic)
    sortTable(n, target2, false, sortLogic)
}

// JavaScript program to illustrate
// Table sort for both columns and both directions.
function sortTable(n, target, isCheckboxTable, typeOfSort, recordRowType = "tr" ) {
    let tableBody;
    tableBody = document.getElementById(target);
    let i, x, y, count = 0;
    let switching = true;
    let table = document.querySelector(`#${tableBody.getAttribute("id")}`).parentElement
    // Order is set as ascending
    let direction = "ascending";
    let sortImages
    if(recordRowType == "tr"){
        sortImages = document.querySelectorAll(`#${table.getAttribute("id")} >thead>tr>th>button>img`)
    }
    else{
        sortImages = document.querySelectorAll(`#${table.getAttribute("id")} table>thead>tr>th>button>img`)
    }

    let selectedSortImages = document.querySelector(`#${table.getAttribute("id")} th:nth-of-type(${n + 1})>button>img`)
    for(const img of sortImages){
        img.setAttribute("src", "/uswds/img/usa-icons/sort_arrow.svg")
        img.setAttribute("alt", "")
    }
    // Run loop until no switching is needed
    while (switching) {
        switching = false;
        let rows = tableBody.getElementsByTagName(recordRowType);
        let sortLogicAscending
        let sortLogicDescending
        //Loop to go through all rows
        let Switch = false;
        for (i = 0; i < (rows.length - 1); i++) {
            // Fetch 2 elements that need to be compared
            if(recordRowType == "tr"){
                x = rows[i].children[n];
                y = rows[i + 1].children[n];
            }
            //Target the tbody's first row and get the column
            else{
                x = rows[i].firstElementChild.children[n]
                y = rows[i + 1].firstElementChild.children[n]
            }
            switch(typeOfSort){
                case "text":
                    sortLogicAscending  = x.textContent.toLowerCase() > y.textContent.toLowerCase()
                    sortLogicDescending = x.textContent.toLowerCase() < y.textContent.toLowerCase()
                    break
                case "date":
                    sortLogicAscending = sortDateLogic(x.innerHTML, y.innerHTML, true)
                    sortLogicDescending = sortDateLogic(x.innerHTML, y.innerHTML, false)
                    break
                case "fileSize":
                    sortLogicAscending = parseInt(x.innerHTML.split(" ")[0]) > parseInt(y.innerHTML.split(" ")[0])
                    sortLogicDescending = parseInt(x.innerHTML.split(" ")[0]) < parseInt(y.innerHTML.split(" ")[0])
                    break
                case "tabularOnly":
                    sortLogicAscending = x.getAttribute('value') == 'false' && y.getAttribute('value') == 'true'
                    sortLogicDescending = x.getAttribute('value') == 'true' && y.getAttribute('value') == 'false'
                    break
                case "versionCheck":
                    sortLogicAscending = x.getAttribute('value') > y.getAttribute('value')
                    sortLogicDescending = x.getAttribute('value') < y.getAttribute('value')
                    break
            }
            // Check the direction of order
            if (direction == "ascending") {
                if(sortLogicAscending)
                // Check if 2 rows need to be switched
                {
                    // If yes, mark Switch as needed and break loop
                    Switch = true;
                    break;
                }
            } else if (direction == "descending") {
                // Check direction
                if(sortLogicDescending)
                    {
                    // If yes, mark Switch as needed and break loop
                    Switch = true;
                    break;
                }
            }
        }
        if (Switch) {
            // Function to switch rows and mark switch as completed
            rows[i].parentNode.insertBefore(rows[i + 1], rows[i]);
            switching = true;

            // Increase count for each switch
            count++;
        } else {
            // Run while loop again for descending order
            if (count == 0 && direction == "ascending") {
                direction = "descending";
                switching = true;
            }
        }
    }
    //Change Icon here
    if(direction == "ascending"){
        selectedSortImages.setAttribute("src", "/uswds/img/usa-icons/arrow_downward.svg")
        selectedSortImages.setAttribute("alt", "")
    }
    else if(direction == "descending"){
        selectedSortImages.setAttribute("src", "/uswds/img/usa-icons/arrow_upward.svg")
        selectedSortImages.setAttribute("alt", "")
    }
}

/***************End Sort logic***********************/

/***************End Table Functions*********************/

// This class contains all the necessary pieces to create a progress screen for either the import or delete actions
class ProgressDisplay {
    constructor() {
        this.progressBarSuccess = document.getElementById('progressBarSuccess')
        this.progressBarFail = document.getElementById('progressBarFail')
        this.progressTitle = document.getElementById('progressTitle')
        this.progressCounterMessage = document.getElementById('progressCounterMessage')
        this.progressListButtonText = document.getElementById('progressListButtonText')
        this.progressText = document.getElementById("progressText")
        this.progressContainer = document.getElementById("progressScreenContainer")
        this.progressList = document.getElementById("progressList")
        this.closeProgressModal = document.getElementById("closeProgressModal")
        this.progressListButton = document.getElementById("progressListButton")
        this.stopProgressButton = document.getElementById("stopProgress")
        this.errorDiv = document.getElementById("progressErrorDiv")
        this.toggleErrovDiv = document.getElementById("toggleProgressErrorDiv")
        this.timerDisplay = document.getElementById("timerCount")
    }

    progressScreenSetup(subfolders, action) {
        //Reset the display for loaded message and loading screen
        this.progressContainer.removeAttribute("style")
        this.stopProgressButton.removeAttribute("style")
        this.closeProgressModal.setAttribute("style", "display:none;")
        this.progressListButton.setAttribute("style", "display:none;")
        this.progressList.classList.remove("show")
        this.progressList.innerHTML = ""
        //Reset loading bar
        this.progressBarSuccess.classList.remove('bg-info')
        this.progressBarSuccess.setAttribute('style', 'width:2%')
        this.progressBarSuccess.setAttribute('aria-valuenow', '0')
        this.progressBarSuccess.setAttribute('aria-valuemax', `${subfolders.length}`)
        this.progressBarSuccess.classList.add("progress-bar-animated", "progress-bar-striped")
        this.progressBarSuccess.classList.remove("bg-danger", "bg-success")
        //Reset failed loading bar
        this.progressBarFail.setAttribute('style', 'width:0%')
        this.progressBarFail.setAttribute('aria-valuenow', '0')
        this.progressBarFail.setAttribute('aria-valuemax', `${subfolders.length}`)
        this.progressBarFail.classList.add("progress-bar-animated")
        //Reset Error messages
        this.errorDiv.innerHTML = ""
        this.toggleErrovDiv.setAttribute("style", "display:none;")
        this.errorDiv.classList.remove("show")
        //Set the StopProgress buttons onClick function to include the action (either 'import' or 'delete')
        this.stopProgressButton.setAttribute("onClick", `stoppingProgress('${action}')`)
        //Set Progress Screen Image
        if (action == 'import') {
            document.getElementById('progressImgImport').removeAttribute('hidden')
            document.getElementById('progressImgDelete').setAttribute('hidden', '')
        } else {
            document.getElementById('progressImgDelete').removeAttribute('hidden')
            document.getElementById('progressImgImport').setAttribute('hidden', '')
        }
    }

    startTimer(element){
        this.timerDisplay.innerHTML = "00:00:00"
        var startTime = Date.now()
        this.timerDisplay = setInterval(function(){
            element.innerHTML = formatTime(Date.now() - startTime)
        },
        1000)
    }

    stopTimer() {
        clearInterval(this.timerDisplay)
    }

    /**Halts the loading style and change bar to green. Only applies to the success bar. */
    stopProgressBarSuccess(){
        this.progressBarSuccess.classList.remove("progress-bar-animated", "progress-bar-striped")
        this.progressBarSuccess.classList.add("bg-success")
    }

    /**Halts the loading style and change bar to green. Only applies to the success bar.*/
    stopProgressBarFail(){
        this.progressBarSuccess.classList.remove("progress-bar-animated", "progress-bar-striped")
        this.progressBarSuccess.classList.add("bg-danger")
    }
}

/**Populates the text in the toggleProgressErrorDiv*/
function populateFailedProgressMessage(failedAreas, action){
    // call progressDisplay class constructor to define elements
    let progressDisplay = new ProgressDisplay()
    if (progressDisplay.toggleErrovDiv.hasChildNodes()) {
        while (progressDisplay.toggleErrovDiv.firstChild) {
            progressDisplay.toggleErrovDiv.firstChild.remove();
        }
    }
    let actionValue = action == 'import' ? "import" : "delete" // using a ternary operator

    let alertMessage = `${Object.keys(failedAreas).length} areas have failed ${actionValue}.`
    populateAlertBtnAccordions("error", alertMessage, progressDisplay.toggleErrovDiv)
}

/**Populates a list of successfully imported/deleted areas on the progress screen*/
function populateSuccessfulProgressMessage(loadedAreas, action){
    // call progressDisplay class constructor to define elements
    let progressDisplay = new ProgressDisplay()
    //set attributes
    progressDisplay.closeProgressModal.removeAttribute("style")
    if(loadedAreas.length > 0){
        progressDisplay.progressListButton.removeAttribute("style")
    }
    progressDisplay.stopProgressButton.setAttribute("style", "display:none;")
    progressDisplay.progressList.innerHTML = ""
    for(const folder in loadedAreas){
        let actionValue = action == 'import' ? "imported" : "deleted" // using a ternary operator
        let alertMessage = `${loadedAreas[folder]} successfully ${actionValue}.` // need to swap between import/delete wording
        populateAlertBtnAccordions("success", alertMessage, progressDisplay.progressList)
    }
}

function stoppingProgress(action){
    // call progressDisplay class constructor to define elements
    let progressDisplay = new ProgressDisplay()
    progressDisplay.progressBarSuccess.setAttribute('style', 'width:100%;')
    progressDisplay.progressBarSuccess.classList.add("bg-info")
    progressDisplay.progressTitle.innerHTML = `Stopping ${action}...`
    stopProgress = true
}

async function enableDisableAdvancedImportOptions() {
    const generateRasterChecked = document.getElementById('generateRaster').checked
    const overrideGridSizeInput = document.getElementById('override-grid-size-form')
    if (generateRasterChecked) {
        overrideGridSizeInput.style.display = "block"
    } else {
        overrideGridSizeInput.style.display = "none"
    }
}

/********************************************SDV Logic**************************************/


document.getElementById("sdvSearchText").addEventListener("keyup", (e) => {searchUserInput(e)})

/**Takes user SDV rating options search input and displays relevant rating option results*/
async function searchUserInput(e) {
    if(e.key === "Tab") {
        return
    }
    await delay(500)
    var sdvSearchInput = document.getElementById("sdvSearchText").value
    if (sdvSearchInput == "") {
        SDVFunctions.getSDVAttributesByFolder()
    }

    const sdvFolderNameList = document.querySelectorAll(".sdvListAccordion");
    sdvSearchInput = sdvSearchInput.trim().toLowerCase()

    sdvFolderNameList.forEach((sdvListItem) => {
        var sdvListAccordionElem = document.getElementById(sdvListItem.id)
        var sdvRatingOptionList = sdvListAccordionElem.querySelectorAll(".sdvListAttribute")
        var hasInner = false

        let elemSdvFolderListItem = sdvListItem.querySelector(".sdvFolderListItem")
        let elemSdvAttribute = sdvListItem.querySelector(".sdvAttributesList")

        if (sdvListAccordionElem.firstElementChild.innerHTML.toLowerCase().includes(sdvSearchInput)) {
            // if user input search is in SDV folder name
            sdvListAccordionElem.style.display = "block"
            sdvRatingOptionList.forEach((sdvRatingOptionItem) => {
                sdvRatingOptionItem.style.display = "block"
                elemSdvFolderListItem.setAttribute("aria-expanded", "false")
                elemSdvAttribute.setAttribute("hidden", "true")
            })
        } else {
            // if user input search is NOT in SDV folder name
            // search rating options in accordion:
            sdvRatingOptionList.forEach((sdvRatingOptionItem) => {
                if (sdvRatingOptionItem.firstElementChild.innerText.toLowerCase().includes(sdvSearchInput)) {
                    // if user search input is in adv attribute name
                    hasInner = true
                    sdvRatingOptionItem.style.display = "block"
                    sdvListAccordionElem.style.display = "block"

                    elemSdvFolderListItem.setAttribute("aria-expanded", "true")
                    elemSdvAttribute.removeAttribute("hidden")

                } else {
                    //  user search input is not in sdv attribute name AND not in SDV folder name
                    sdvRatingOptionItem.style.display = "none"
                    if (hasInner == false) {
                        sdvListAccordionElem.style.display = "none"
                    }
                }
            })
        }
    });
}

var sdvLoadingScreen
//var ratingDbTableName


/********************************************End SDV Logic*********************************************/

function finishLoading(){
    $("#landingPageContainer").attr("aria-hidden", false)
    $("#startupLoadingMsg").text("Finished startup processes.")
    $("#closeStartupLoadingScreen, #startupDoneLoadingImg, #startupLoadingSpinner").toggle()
    $("#closeStartupLoadingScreen").focus()}
    $("#startupLoadingScreen>.subpage-display--body").attr("aria-busy", false)

//Documentation at Mozilla states that the unload event suite should not be used and is not reliably executed.
        // The pagehide has not been thoroughly tested on my end however
        //The sendBeacon seems to work even after being idle for extended periods of time.
window.addEventListener('pagehide', function(){
    navigator.sendBeacon('http://127.0.0.1:8083/close')
})

//Send any unhandled errors to the log file. NOTE: STACK IS NONSTANDARD and should only be used as a last resort.
//Potential errors should be placed inside of a try/catch block in order to avoid this catch all.
window.addEventListener('error', e => {
        logJavaScriptError(e.error.stack)
})

//Log errors that occured in a promise statement
window.addEventListener('unhandledrejection', e =>{
    logJavaScriptError(e.reason.stack)
})

//Present a warning to users when trying to navigate away.
window.onbeforeunload = function(){
    return "Are you sure you want to leave this page?"
}

//When the webpage first loads, check to see if the server is running. Then issue a request to populate the tree view under the create database tab
function parsePortalVersion(versionText) {
    // Compare the numeric release portion only. This treats a pipeline value
    // such as 1.0.0.conscieng-51.56 as the same public release as 1.0.0.
    const match = String(versionText ?? '').trim().match(/^v?(\d+(?:\.\d+)*)/i);
    return match ? match[1].split('.').map(Number) : [];
}

function comparePortalVersions(leftVersion, rightVersion) {
    const left = parsePortalVersion(leftVersion);
    const right = parsePortalVersion(rightVersion);
    const length = Math.max(left.length, right.length);

    if (length === 0) {
        return 0;
    }

    for (let index = 0; index < length; index++) {
        const leftPart = left[index] ?? 0;
        const rightPart = right[index] ?? 0;
        if (leftPart > rightPart) return 1;
        if (leftPart < rightPart) return -1;
    }
    return 0;
}

function parseVersionFile(versionText) {
    const lines = String(versionText ?? '').split(/\r?\n/).map(line => line.trim()).filter(Boolean);
    return {
        version: lines[0] ?? '',
        releaseDate: lines[1] ?? '',
        downloadURL: lines[2] ?? ''
    };
}

function formatReleaseDate(dateText) {
    const match = String(dateText ?? '').match(/^(\d{4})-(\d{2})-(\d{2})$/);
    if (!match) return dateText;
    const date = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
    return date.toLocaleDateString('en-US', {year: 'numeric', month: 'long', day: 'numeric'});
}

async function showPortalUpdateNotice(currentVersion, newestVersion, releaseDate, downloadURL) {
    const releaseText = document.getElementById('ssurgoPortalUpdateModalRelease');
    const downloadButton = document.getElementById('ssurgoPortalUpdateDownloadButton');
    const statusText = document.getElementById('ssurgoPortalUpdateStatus');
    const openModalButton = document.getElementById('ssurgoPortalUpdateModalBtn');
    if (!releaseText || !downloadButton || !statusText || !openModalButton) return;

    const formattedDate = formatReleaseDate(releaseDate);
    releaseText.textContent = formattedDate
        ? `SSURGO Portal ${newestVersion} was released ${formattedDate}.`
        : `SSURGO Portal ${newestVersion} is available.`;

    if (!downloadURL) {
        downloadButton.removeAttribute('href');
        downloadButton.setAttribute('aria-disabled', 'true');
        statusText.classList.remove('display-none');
        statusText.textContent = 'The download location is unavailable. For assistance, contact SoilsHotline@usda.gov.';
    } else {
        downloadButton.href = downloadURL;
        downloadButton.removeAttribute('aria-disabled');
        statusText.classList.add('display-none');
        statusText.textContent = '';
    }

    downloadButton.onclick = (event) => {
        event.preventDefault();
        if (!downloadURL || downloadButton.getAttribute('aria-disabled') === 'true') return;

        // Open Box in a new tab. Do not test the window.open return value: with
        // noopener, browsers may return null even though the tab opened correctly.
        window.open(downloadURL, '_blank', 'noopener,noreferrer');

        // Explicitly terminate the Portal process after opening the download page.
        window.onbeforeunload = null;
        fetch('http://127.0.0.1:8083/shutdownPortal', {method: 'POST', keepalive: true})
            .catch(() => {});

        document.body.innerHTML = `
            <main class="grid-container padding-y-5">
                <div class="usa-alert usa-alert--info">
                    <div class="usa-alert__body">
                        <h1 class="usa-alert__heading">SSURGO Portal Closed</h1>
                        <p class="usa-alert__text">The download page has been opened. You may close this browser tab.</p>
                    </div>
                </div>
            </main>`;
    };

    openModalButton.click();
}

function populateSSURGOPortalHelpFromCookies() {
    const values = {
        helpApplicationVersion: BrowserStorage.getCookie("ApplicationVersion") || 'Unknown',
        helpTemplateVersion: BrowserStorage.getCookie("SQLiteSSURGOTemplateVersion") || 'Unknown',
        helpSSURGOVersion: BrowserStorage.getCookie("SSURGOVersion") || 'Unknown'
    };
    Object.entries(values).forEach(([id, value]) => {
        const element = document.getElementById(id);
        if (element) element.textContent = value;
    });
    return values;
}

function copySSURGOPortalSupportInfo() {
    const values = populateSSURGOPortalHelpFromCookies();
    const logLocation = 'The same folder where the SSURGO Portal .pyz file is located.';
    const supportText = `SSURGO Portal Support Information\n\nApplication Version: ${values.helpApplicationVersion}\nSQLite SSURGO Template Version: ${values.helpTemplateVersion}\nSSURGO Version: ${values.helpSSURGOVersion}\nLog File Location: ${logLocation}`;
    const status = document.getElementById('copySupportStatus');

    navigator.clipboard.writeText(supportText).then(() => {
        status.textContent = 'Support information copied to the clipboard.';
        status.classList.remove('display-none');
    }).catch(() => {
        status.textContent = 'Unable to copy automatically. Please copy the support information shown above.';
        status.classList.remove('display-none');
    });
}

// Populate only when Help is deliberately opened. This does not participate in startup.
document.addEventListener('click', event => {
    if (event.target.closest('.contactUs')) {
        populateSSURGOPortalHelpFromCookies();
    }
    if (event.target.closest('#copySupportInfoBtn')) {
        copySSURGOPortalSupportInfo();
    }
    if (event.target.closest('.soilsHotlineEmail')) {
        event.preventDefault();
        const unloadWarning = window.onbeforeunload;
        window.onbeforeunload = null;
        window.location.href = 'mailto:SoilsHotline@usda.gov';
        setTimeout(() => { window.onbeforeunload = unloadWarning; }, 2000);
    }
});

window.onload = async function(){
    await fetch(
        "http://127.0.0.1:8083/serverStatus", {method: 'HEAD'}
    ).then(response => {
        if(!response.ok){
            $('#serverClosedModal').modal("show")
        }}
    ).catch(function(){
        $('#serverClosedModal').modal("show")
    })
    // The internet check can take several seconds, so it runs in the background instead of holding up the page.
    checkInternetConnection();
    await modulesReady
    RasterFunctions.setupListeners()
    DatabaseFunctions.setupListeners();

    // a quick POC that won't run because mapIt is already defined inside of the myDownloaderFunctions
    // the following lines can be commented out for a quick test

    //const mapIt2 = new (await import("/static/SubComponents/JsComponents/leafletComponent.mjs")).default
    //mapIt2.subscribe((shapefileFeatureGroup) => {
    //        console.log("Value changed to:", shapefileFeatureGroup);
    //});
    //mapIt2.shapefileFeatureGroup = Math.random().toString(10)
    //mapIt2.shapefileFeatureGroup = Math.random().toString(15)
  //TODO: This will have to be further looked in the scenario where sapoly.geojson is not immediately accessible
    DownloaderFunctions.setupDownloader()

    await DatabaseFunctions.getDatabaseTemplateCatalog()
    //If ApplicationVersion is set, then plan to do the test of current vs newest
    let verTest = true
    let curVersion = BrowserStorage.getCookie("ApplicationVersion")
    if(BrowserStorage.cookieExists("ApplicationVersion")){
        if (curVersion === '0.0.0.0') {
            fetch('http://127.0.0.1:8083/tlogger/debug:Test%20Version%20Detected')
            verTest = false
        }
    } else {
        verTest = false
        fetch('http://127.0.0.1:8083/tlogger/warning:Version%20Cookie%20Not%20Set')
    }

    //Set the version number for every element that is expecting updates
    let versionTexts = document.getElementsByClassName("versionNumText")
    for(let el in versionTexts){
        versionTexts[el].innerText = "v" + curVersion
    }

    //test if there is internet connectivity
    if(navigator.onLine === false) {
        verTest = false
        fetch('http://127.0.0.1:8083/tlogger/warning:No%20Internet%20Connection')
    }
    let newestVersion
    let newestReleaseDate
    let newestDownloadURL
    //Proceed if the Browser has internet access and the curVersion cookie is set
    if (verTest) {
        //Attempt to get the most recent SSURGO Portal version number
        await fetch('http://127.0.0.1:8083/getVersion')
            .then(response => response.text())
            .then(data => {
                const versionFile = parseVersionFile(data)
                newestVersion = versionFile.version
                newestReleaseDate = versionFile.releaseDate
                newestDownloadURL = versionFile.downloadURL
                //in /getVersion in webpage.py, there are two error scenarios that return a string that begins with 'Error'
                if (newestVersion.startsWith('Error')) {
                    verTest = false
                    let errorMsg = 'warning:' + newestVersion.replace(' ','%20')
                    fetch('http://127.0.0.1:8083/tlogger/'+errorMsg)
                }
        })
        //Proceed if most recent SSURGO Portal version number was retreived
        if (verTest === true) {
            const versionComparison = comparePortalVersions(curVersion, newestVersion)
            if (versionComparison >= 0) {
                fetch('http://127.0.0.1:8083/tlogger/info:SSURGO%20Portal%20is%20up%20to%20date')
            } else {
                fetch('http://127.0.0.1:8083/tlogger/info:' + encodeURIComponent(`Newer SSURGO Portal version available - ${newestVersion} (running ${curVersion})`))
                await showPortalUpdateNotice(curVersion, newestVersion, newestReleaseDate, newestDownloadURL)
            }
        }
    }
    finishLoading()
}


/**Used to select all checkboxes.*/
function selectDeselectAll(elementClass, masterCheckbox){
    let master = document.getElementById(masterCheckbox)
    var checkboxes = document.getElementsByClassName(elementClass);
    if(master.checked){
        for(var i=0; i<checkboxes.length; i++){
            if(checkboxes[i].type=='checkbox'){
                checkboxes[i].checked=true;
            }
        }
    }
    else{
        for(var i=0; i<checkboxes.length; i++){
            if(checkboxes[i].type=='checkbox')
                checkboxes[i].checked=false;
        }
    }
    if(elementClass == 'dataCheckbox'){
        getSelectedCheckboxes(dbTableId)
    }
    else{
        getSelectedCheckboxes(importTableId)
    }
}

/**Used to return the current time Format is hh:mm:ss.ms*/
function currentTime(){
    var time = new Date()
    var displayTime = time.getHours() + ":" + time.getMinutes() + ":" + time.getSeconds() + "." + time.getMilliseconds()
    return displayTime
}

function showCustomMessage(message) {
    // Create a new <div> element
    const customMessageDiv = document.createElement("div");

    // Set the message content
    customMessageDiv.textContent = message;

    // Add styling (optional)
    customMessageDiv.style.backgroundColor = "#f0f0f0";
    customMessageDiv.style.padding = "10px";
    customMessageDiv.style.border = "1px solid #ccc";

    // Append the <div> to a container (e.g., the body)
    document.body.appendChild(customMessageDiv);

    // Optionally, remove the message after a few seconds
    setTimeout(() => {
        document.body.removeChild(customMessageDiv);
    }, 3000); // Remove after 3 seconds (adjust as needed)
}

$("#limitFolderNavigation").on("change", function(e){
    let value = this.value === "true"
    BrowserStorage.setLocalStorage("limitnavigationdepth", value)
    //executeFolderTreeRequest(importTreeViewTable.tableId, rootPath, false, updatedValue('ssaSearchTextbox'))
    FolderNavigation.executeFolderTreeRequest(importTreeViewTable.tableId, rootPath, false, updatedValue('ssaSearchTextbox'))
    selectLimitNavigationOptions(value)
})

//Keyboard trap for Version notification (508)
$("#downloadButton").on('keydown', function(e) {
    //If tab key is pressed without having shift also pressed:
    if(e.key == "Tab" && !e.shiftKey){
        e.preventDefault()
        $("#closeVersionModalBtn").focus()
    }
})

//-------------------------Switch input toggles----------------------
function togglePath(clickableContainer, editableContainer){
    $(`#${clickableContainer}`).toggle()
    $(`#${editableContainer}`).toggle()
    if($(`#${editableContainer}`).is(':visible')){
        $(`#${editableContainer}`).focus()
    }
}

/**Method to toggle the attributes of the editable path when the user toggles between the button and editable paths */
function togglePathIcon(event){
    let img = $(event).find('img')
    if(img.attr('src') == '/static/images/changePathToEdit.svg'){
        img.attr('src', '/static/images/checkmarkHollow.svg')
        img.attr('alt', 'Switch to selectable path input')
        $(event).attr('aria-label', 'Switch to selectable path input')
        $(event).attr("style", "top:2px;")
    }
    else{
        img.attr('src', '/static/images/changePathToEdit.svg')
        img.attr('alt', 'Switch to typeable path input')
        $(event).attr('aria-label', 'Switch to typeable path input')
        $(event).attr("style", "top:-5px;")
    }
}

$("#displayTreePath").click(function(){
    togglePath("clickablePathContainer", "databaseTextBox")
    togglePathIcon(this)
})

$("#ssaDisplayTreePath").click(function(){
    togglePath("ssaClickablePathContainer", "ssaTextBox")
    togglePathIcon(this)
})

$("#downloadDisplayTreePath").click(function(){
    togglePath("downloadClickablePathContainer", "downloadTextBox")
    togglePathIcon(this)
})

//---------------------Select Database & Select Parent SSA Folder Page Toggles---------------------

function resetDownloaderPageLayout() {
    // Restore only the downloader and the main home page state. Do not hide every
    // .subpage-display element: that class is also used by nested components and
    // hiding all of them leaves portions of two screens visible at once.
    $("#homePageContainer, #landingPageContainer, #selectDatabasePage, #selectSSAPage, #selectDownloadPage").hide();
    $("#downloadPageContainer").css({display: "flex", flexDirection: "column", height: "100%"});

    // Re-establish the downloader's own sections without changing nested Portal pages.
    $("#downloadPageContainer > .subpage-display--header, #downloadPageContainer > .subpage-display--footer").css("display", "flex");
    $("#downloadPageSubPageBody").css({display: "flex", flex: "1 1 auto", width: "100%", maxWidth: "100%", minHeight: "0"});
    $("#downloadOptions").show();

    // Respect the existing connectivity state rather than forcing the map visible.
    if ($("#noInternetConnectionContainer").is(":visible") || $("#noGeojsonFileContainer").is(":visible")) {
        $("#downloadMapContainer").hide();
    } else {
        $("#downloadMapContainer").show();
    }

    // Jump to the top of the Portal before measuring Leaflet. The previous page may
    // have left the document scrolled down, which makes the new screen look overlaid.
    window.scrollTo(0, 0);
    requestAnimationFrame(() => requestAnimationFrame(() => {
        if (DownloaderFunctions?.mapIt?._map) {
            DownloaderFunctions.mapIt._map.invalidateSize(true);
        }
    }));
}

Array.from(document.getElementsByClassName("downloadFromWebBtn")).forEach(el => el.addEventListener('click', async function(){
    //For each element with the class "downloadFromWebBtn" add a listener that will check the internet connection and
    //Display a message if not.
    await checkInternetConnection()
    resetDownloaderPageLayout()
    $('#downloadPageBackBtn').focus()
}))


//Toggle to close the Select Database Page
$("#selectDatabasePageBackBtn").click(function(){
    let lastView = $(this).attr('lastView')
    $(`#selectDatabasePage, #${lastView}`).toggle()
})

//Toggle to close the Select SSA Parent Folder Page
$("#selectSSAPageBackBtn").click(function(){
    $("#selectSSAPage, #homePageContainer").toggle()
})

// Handles "Go Back" functionality from SSA Downloads page
$("#selectDownloadPage").click(function(){
    DownloaderFunctions.mapIt._map.invalidateSize(true); // refresh map size
})


//Toggle to close the Select SSA Parent Folder Page
$("#selectDownloadPageBackBtn").click(function(){
    $("#selectDownloadPage, #downloadPageContainer").toggle()
    $("#downloadPageBackBtn").focus()
    DownloaderFunctions.mapIt._map.invalidateSize(true); // refresh map size
})

//Toggle to close the Progress Modal by clicking the 'Next' Button
$("#closeProgressModal").click(function(){
    $("#homePageContainer, #selectDatabasePage").toggle()
})

//---------------------Tree View Search bar toggles-------------------------
//Toggle search field for Create New Database
$("#newDatabaseSearchBtn").click(function(){
    $("#newDatabaseSearchBtn, #newDatabaseSearch").toggle()
})
$("#newDatabaseSearchTextBtn").click(function(){
    $("#newDatabaseSearch, #newDatabaseSearchBtn").toggle()
})

//Toggle search field for Existing Database
$("#databaseSearchBtn").click(function(){
    $("#databaseSearchBtn, #databaseSearch").toggle()
})

$("#databaseSearchTextBtn").click(function(){
    $("#databaseSearch, #databaseSearchBtn").toggle()
})

//Toggle search field for Existing Database Modal
$("#databaseSearchBtnModal").click(function(){
    $("#databaseSearchBtnModal, #databaseSearchModal").toggle()
})
$("#databaseSearchTextBtnModal").click(function(){
    $("#databaseSearchModal, #databaseSearchBtnModal").toggle()
})
//Toggle search field for SSA Modal
$("#ssaSearchBtn").click(function(){
    $("#ssaSearchBtn, #ssaSearchContainer").toggle()
})
$("#ssaSearchTextBtn").click(function(){
    $("#ssaSearchContainer, #ssaSearchBtn").toggle()
})

//--------------Toggles for Advanced Options--------------
$("#importNavLink").click(function(){
    $("#selectDatabaseContainer, #importOptionsContainer, #selectFolderContainer").show()
    $("#databaseOptionsContainer, #sdvOptionsContainer, #selectDownloadFolderContainer").hide()
})

$("#databaseNavLink").click(function(){
    $("#selectDatabaseContainer, #databaseOptionsContainer, #selectFolderContainer").show()
    $("#importOptionsContainer, #sdvOptionsContainer, #refreshBtn, #selectDownloadFolderContainer").hide()
})

$("#sdvNavLink").click(function(){
    $("#selectDatabaseContainer, #sdvOptionsContainer").show()
    $("#importOptionsContainer, #databaseOptionsContainer, #selectFolderContainer, #refreshBtn, #selectDownloadFolderContainer").hide()
})

// Toggles for showing content either under the 'Attribute/Folder Description' or 'Rating Options' tab
$("#attributeFolderBtn").click(function(){
    $("#sdvDescriptionsContainer").show()
    $("#sdvRatingOptionsContainer").hide()
})

// Initialize all instances of Popover
var popoverTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="popover"]'))
var popoverList = popoverTriggerList.map(function (popoverTriggerEl) {
    return new bootstrap.Popover(popoverTriggerEl)
})

//--------------------General Functions----------------------

/**Reach out to the python server to have it execute a request and see if WSS can be accessed.*/
async function checkInternetConnection(isButton = false){

    function displayNoInternet(){
        //WSS cannot be reached.
        $("#noInternetConnectionContainer").show()
        $("#downloadMapContainer, #internetDownloadContainer, #downloadOptions, #downloadPageContainer>.subpage-display--footer").hide()
        if(isButton){
            //This prevents the alert from displaying on first load and requires the user to click a button.
            alert("Unable to contact download servers")
        }
        fetch('http://127.0.0.1:8083/tlogger/warning:'+'Host%20unable%20to%20talk%20to%20WSS')
        return false
    }

    function displayNoSapoly(){
        $("#noGeojsonFileContainer").show()
        $("#downloadMapContainer, #internetDownloadContainer, #downloadOptions, #downloadPageContainer>.subpage-display--footer").hide()
    }

    try{
        let geojsonFound = await fetch('http://127.0.0.1:8083/static/sapoly.geojson').then(
            (response) => {return response.ok}).catch(()=>{return false})

        if(!geojsonFound){
            displayNoSapoly()
            return false
        }
        var test = await fetch('http://127.0.0.1:8083/checkInternet', {method:'GET'})
        .then((response) => response.json())
        .then(function(response){
            echo(response)
            if(response.wss_status_code == 200){
                //We are able to communicate with WSS
                //loadExternalResources()
                $("#noInternetConnectionContainer").hide()
                $("#selectDatabaseContainer, #selectFolderContainer, #downloadOptions, #downloadMapContainer, #downloadPageContainer>.subpage-display--footer").show()
                fetch('http://127.0.0.1:8083/tlogger/debug:'+'Host can talk to WSS')
                try {
                    if (typeof DownloaderFunctions !== 'undefined' && DownloaderFunctions && DownloaderFunctions.mapIt && DownloaderFunctions.mapIt._map) {
                        DownloaderFunctions.SSAGrp = L.featureGroup().addTo(DownloaderFunctions.mapIt._map);
                        if (typeof DownloaderFunctions.mapIt._map.invalidateSize === 'function') {
                            DownloaderFunctions.mapIt._map.invalidateSize()
                        }
                    }
                }
                catch(e){
                    // swallow errors in environments (tests) where DownloaderFunctions isn't present
                }
                return true
            }
            else{
                return displayNoInternet()
            }
        })
    }
    catch(error){
        return displayNoInternet()
    }
}

$(window).on("resize", function(){
    /**An issue occurs in the map where the map tiles do not load if the window size changes. This addresses that issue.
     * TODO: This should also be implemented in the map-component.
     */
    try{
        if (typeof DownloaderFunctions !== 'undefined' && DownloaderFunctions && DownloaderFunctions.mapIt && DownloaderFunctions.mapIt._map && typeof DownloaderFunctions.mapIt._map.invalidateSize === 'function'){
            DownloaderFunctions.mapIt._map.invalidateSize()
        }
    }
    catch(e){
        // ignore in test environments
    }
})

/**Convert date object, returned by the Data Loader, into a MM/DD/YYYY format.*/
function formatDate(date){
    let unformattedDate = new Date(date)
    let month = unformattedDate.getMonth() + 1
    let day = unformattedDate.getDate()
    let year = unformattedDate.getFullYear()
    return (`${month}/${day}/${year}`)
}
/** Converts ms into a readable format (hh:mm:ss) */
function formatTime(time){
    let seconds = Math.round(time / 1000)
    let mins = Math.floor(seconds / 60)
    let hours = Math.floor(mins / 60)

    seconds = seconds % 60
    mins = mins % 60
    const readableTime = [
        hours.toString().padStart(2, "0"),
        mins.toString().padStart(2, "0"),
        seconds.toString().padStart(2, "0"),
    ].join(":")

    return readableTime
}

/**Adds a listener to the element that triggers the click function when the enter key is pressed*/
function addEnterEventListener(element){
    element.addEventListener("keypress", function(e){
        if(e.key == "Enter"){
            $(this).trigger("click")
        }
    })
}

/**Adds button functionality to elements that normaly would not have this. I.E. a table row is now tabbable and an enter key will trigger the on click event*/
function addButtonFunctionality(element){
    element.setAttribute("tabindex", 0)
    element.setAttribute("role", "button")
    addEnterEventListener(element)
}

/**For debugging. Simple console.log() action.*/
function echo(message){
    console.log(message)
}

function delay(ms) {
    return new Promise(resolve => setTimeout(resolve, ms))
}

function setRootPath(value){
    rootPath = value
}


try{
    const exportsObj = {
        checkInternetConnection,
        setDatabaseNameAndPath,
        initializeModules,
        setDuplicateToggleDisplay,
        setRootPath,
        selectLimitNavigationOptions,
        sortDateLogic,
        echo,
        ProgressDisplay,
        formatDate,
        formatTime,
        addButtonFunctionality
    }
    Object.defineProperty(exportsObj, 'importTable', {
        get: function(){ return importTable },
        set: function(v){ importTable = v },
        enumerable: true
    })
    Object.defineProperty(exportsObj, 'databaseTable', {
        get: function(){ return databaseTable },
        set: function(v){ databaseTable = v },
        enumerable: true
    })
    module.exports = exportsObj
}
catch{}
