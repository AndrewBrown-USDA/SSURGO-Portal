import * as Constants from './Constants.mjs';
import BrowserStorage from './BrowserStorageFunctions.mjs';
import { databaseTreeViewTable, importTreeViewTable, downloadTreeViewTable, importTable } from './Tables/TableInstances.mjs';
import { sendRequest } from './GeneralHelpers.mjs';
import ImportActivities from './ImportActivities.mjs';
import DatabaseFunctions from './DatabaseFunctions.mjs';
import { loadImportCandidates, shouldShowPretestLoading } from './ImportCandidateLoader.mjs';

export default class FolderNavigation {
    static importSelectionRequestId = 0

    constructor(){
        //throw new Error("FolderNavigation is a static class and cannot be instantiated.");
    }
    /**Set Import Folder cookie, then send request to server to pretest subfolders */
    static async selectSSAParentFolder(path, resetCheckboxes = true, skipPretests = false){
        const requestId = ++FolderNavigation.importSelectionRequestId
        $("#promptUsersToImport").hide()
        $("#promptUsersToImport").attr('aria-hidden', true)
        document.getElementById("importNavLink").click() //Default back to the Import table
        //always reset the importTable.selectedCheckboxes[] array
        if (resetCheckboxes) {
            importTable.selectedCheckboxes = []
        }
        //define elements
        let errorDiv = document.getElementById('errorDiv')
        let loadScreen = document.getElementById('folderLoadingScreen')
        let tableElement = document.getElementById(importTable.tableId)
        let tableFooter = document.getElementById('folderRecordCounter')
        let errorDivBtn = document.getElementById('toggleErrorDiv')
        let duplicateDiv = document.getElementById('duplicateDiv')
        let duplicateDivBtn = document.getElementById('toggleDuplicateDiv')
        let refreshBtn = document.getElementById('refreshBtn')
        //disable buttons while loading
        Array.from(document.getElementsByClassName('toggleDisableOnLoad')).forEach(element => element.disabled = true)
        Array.from(document.getElementsByClassName('nav-link')).forEach(element => element.disabled = false)
        //If table exists, hide
        if(typeof(tableElement) != 'undefined' && tableElement != null){
            tableElement.setAttribute('style', 'display:none;')
            tableFooter.setAttribute('style', 'display:none;')
        }
        if(shouldShowPretestLoading(skipPretests)){
            loadScreen.removeAttribute('style')
        }
        else{
            loadScreen.setAttribute('style', 'display:none;')
        }
        errorDivBtn.setAttribute('style', 'display:none;')
        duplicateDivBtn.setAttribute('style', 'display:none;')
        errorDiv.innerHTML = ''
        duplicateDiv.innerHTML = ''
        BrowserStorage.setLocalStorage(Constants.pretestImportCandidatesRequest, path)
        Constants.GlobalVariables.folderPath = path
        let isTabularOnly = document.getElementById('loadTabularData').checked
        let data = {'request' : Constants.pretestImportCandidatesRequest, 'database' : Constants.GlobalVariables.databasePath, 'root' : Constants.GlobalVariables.folderPath, 'istabularonly': isTabularOnly, 'skippretest': skipPretests}
        const response = await loadImportCandidates(sendRequest, data, resetCheckboxes)

        if(requestId != FolderNavigation.importSelectionRequestId){
            return
        }

        setErrorToggleDisplay()
        importTable.data = response.subfolders
        ImportActivities.getTotalFolders(response.subfolders)
        ImportActivities.buildImportTable()
        FolderNavigation.setFolderName(Constants.GlobalVariables.folderPath)
        if(importTable.errorFolders > 0){
            document.getElementById('toggleErrorDiv').removeAttribute('style')
        }
        else{
            document.getElementById('toggleErrorDiv').setAttribute('style', 'display: none')
        }
        if(Object.keys(importTable.duplicateSSAs).length > 0){
            document.getElementById('toggleDuplicateDiv').removeAttribute('style')
        }
        else{
            document.getElementById('toggleDuplicateDiv').setAttribute('style', 'display: none')
        }
        setDuplicateToggleDisplay(importTable.duplicateSSAs)

        //Display table and hide loading message
        tableElement = document.getElementById(importTableId) //redefine table. This is necessary if the table did not exist before sendData.
        tableFooter = document.getElementById('folderRecordCounter')
        loadScreen.setAttribute('style', 'display:none;')
        tableElement.removeAttribute('style')
        tableFooter.removeAttribute('style')
        refreshBtn.setAttribute('style', 'display: block') //display refreshBtn after building table
        //re-execute pre-tests when the "Refresh" button is clicked
        $("#refreshBtn").off("click") //Remove any previous click events to avoid multiple calls
        $("#refreshBtn").click(function(){
            FolderNavigation.selectSSAParentFolder(Constants.GlobalVariables.folderPath, false)
        })
        //re-execute pre-tests when the "Load Tabular Data Only" button is clicked
        $("#loadTabularData").off("click") //Remove any previous click events to avoid multiple calls
        $("#loadTabularData").click(function(){
            FolderNavigation.selectSSAParentFolder(Constants.GlobalVariables.folderPath, false)
        })
        //re-enable buttons after pretests are complete
        Array.from(document.getElementsByClassName('toggleDisableOnLoad')).forEach(element => element.disabled = false)
        if(databaseTable.selectedCheckboxes.length <= 0){
            document.getElementById('deleteBtn').disabled = true
        }
        if (importTable.selectedCheckboxes.length <= 0) {
            document.getElementById('importBtn').disabled = true
        }
    }
    /**Sends "getfoldertree" request to the server*/
    static async executeFolderTreeRequest(request, path, showfiles, folderPattern = "", isCloseMissingObjectModal = false){
        //Variable to gather the value of the tree view current path. We cannot use rootPath as the value could be the opposite tree view value
        let goodPath = await FolderNavigation.continuePathNavigation(request, path, showfiles, folderPattern)
        if(!goodPath){
            return
        }
        const requestLocation = request
        let maxdepth
        let limitNavigationChoice
        //If cookie exists set use that value, else default to true
        if(BrowserStorage.getLocalStorage("limitnavigationdepth") != undefined){
            limitNavigationChoice = BrowserStorage.getLocalStorage("limitnavigationdepth") === 'true'
        }
        else{
            limitNavigationChoice = true
        }
        if (!showfiles){
            //User uses the suggested depth. MUST USE maxdepth OF 1!
            maxdepth = 1
        }
        else{
            maxdepth = 0
        }
        //Clean up paths. We will send out the file path using the "/" as this simplifies the response returned
        Constants.GlobalVariables.rootPath = path.replaceAll('\\', '/')
        Constants.GlobalVariables.rootPath = Constants.GlobalVariables.rootPath.replaceAll ('//', '/')
        let data = {'request': Constants.getFolderTreeRequest, 'path': Constants.GlobalVariables.rootPath, 'folderpattern' : `.*${folderPattern}.*`, 'ignorefoldercase': true,
            'filepattern' : `.*${folderPattern}.*`, 'ignorefilecase': true, 'showfiles': showfiles, 'maxdepth': maxdepth}
        let response = await sendRequest(data)
        if(requestLocation == Constants.databaseTreeViewTableId){
            //Builds out the tree view for selecting a database
            let search = databaseTreeViewTable.searchInputField
            $(search).off("change") //Remove any previous change events to avoid multiple calls
            search.addEventListener('change', () => {
                FolderNavigation.executeFolderTreeRequest(databaseTreeViewTable.tableId, Constants.GlobalVariables.rootPath, false, updatedValue(databaseTreeViewTable.searchInputFieldId))
            })
            //search.setAttribute('onchange', `executeFolderTreeRequest('${databaseTreeViewTable.tableId}', "${rootPath}", true, updatedValue('databaseSearchText'))`)
            databaseTreeViewTable.data = response.nodes
            databaseTreeViewTable.populateTreeViewTable()
        }
        else if(requestLocation == Constants.importTreeViewTableId){
            //Builds out the tree view to select an SSA parent folder
            let search = importTreeViewTable.searchInputField //Set the id of the search bar.
            $(search).off("change") //Remove any previous change events to avoid multiple calls
            search.addEventListener('change', () => {
                FolderNavigation.executeFolderTreeRequest(importTreeViewTable.tableId, Constants.GlobalVariables.rootPath, false, updatedValue(importTreeViewTable.searchInputFieldId))
            })
            importTreeViewTable.data = response.nodes
            importTreeViewTable.populateTreeViewTable()
            importTreeViewTable.treeViewContainsSsurgo("hasSsurgoDataMessage")
            //$("#selectSsurgoFolderFinalizeBtn").off("click") //Remove any previous click events to avoid multiple calls
            //$("#selectSsurgoFolderFinalizeBtn").on("click", () => {FolderNavigation.selectSSAParentFolder(Constants.GlobalVariables.rootPath)})
        }
        else if(requestLocation == Constants.downloadTreeViewTableId){
            //Builds out the tree view to select a download folder
            let search = downloadTreeViewTable.searchInputField //Set the id of the search bar.
            $(search).off("change") //Remove any previous change events to avoid multiple calls
            search.addEventListener('change', () => {
                FolderNavigation.executeFolderTreeRequest(downloadTreeViewTable.tableId, Constants.GlobalVariables.rootPath, false, updatedValue(downloadTreeViewTable.searchInputFieldId))
            })
            downloadTreeViewTable.data = response.nodes
            downloadTreeViewTable.populateTreeViewTable()
            downloadTreeViewTable.treeViewContainsSsurgo("hasSsurgoDataMessage")
        }

        if(requestLocation == Constants.databaseTreeViewTableId){
            databaseTreeViewTable.editablePath.oldvalue = Constants.GlobalVariables.rootPath
        }
        else if(requestLocation == Constants.importTreeViewTableId){
            importTreeViewTable.editablePath.oldvalue = Constants.GlobalVariables.rootPath
        }
        else if(requestLocation == Constants.downloadTreeViewTableId){
            downloadTreeViewTable.editablePath.oldvalue = Constants.GlobalVariables.rootPath
        }

        // Refocus cursor to file path after closing Missing Object modal
        if (isCloseMissingObjectModal == true) {
            // focus DB selection filepath
            if($("#clickablePathOL").is(":visible")) {
                document.getElementById("clickablePathOL0").focus()
            }
            // focus SSURGO Data folder selection filepath
            if($("#ssaClickablePathOL").is(":visible")) {
                document.getElementById("ssaClickablePathOL0").focus()
            }
            // focus to DB selection filepath textbox
            if($(databaseTreeViewTable.editablePath).is(":visible")) {
                databaseTreeViewTable.editablePath.focus()
            }
            // focus to SSURGO Data folder selection filepath textbox
            if($(importTreeViewTable.editablePath).is(":visible")) {
                importTreeViewTable.editablePath.focus()
            }
            if($(downloadTreeViewTable.editablePath).is(":visible")){
                downloadTreeViewTable.editablePath.focus()
            }
        }
    }
    static setFolderName(path){
        let folderName = path.split('/')
        if(folderName[folderName.length -1] == ""){
            folderName.pop()
        }
        folderName = folderName[folderName.length-1]
        document.getElementById('selectedFolderNameTitle').innerHTML = "Change Folder of SSURGO Data"
        // start change Selected Folder Name tooltip
        let selectedFolderName = document.getElementById('selectedFolderName')
        if(selectedFolderName){
            selectedFolderName.nextElementSibling.innerHTML = "Click “Browse” to select a different folder of SSURGO data."
        }
        // end change Selected Folder Name tooltip
        document.getElementById('selectedFolderNameBrowseBtn').title = "Click “Browse” to select a different folder of SSURGO data."
        if(selectedFolderName){
            document.getElementById('selectedFolderName').setAttribute('placeholder', folderName)
        }

    }
    static async continuePathNavigation(request, path, showfiles, folderPattern, toggleWarnings = true){
        path = path.replaceAll("\\", "/")
        let pathCheck = await FolderNavigation.doesPathExist(path)
        let object
        if(request == Constants.databaseTreeViewTableId){
            object = databaseTreeViewTable.editablePath
        }
        else if(request == Constants.importTreeViewTableId){
            object = importTreeViewTable.editablePath
        }
        else if(request == Constants.downloadTreeViewTableId){
            object = downloadTreeViewTable.editablePath
        }
        let parentPath = object.oldvalue
        if(parentPath == undefined){
            parentPath = object.value
        }
        parentPath = parentPath.replaceAll("\\", "/")
        if(parentPath == path){
            parentPath = parentPath.split("/").slice(0, -1).join("/")
        }
        if(pathCheck["failedfolders"].length != 0){
            let oldPathCheck = await FolderNavigation.doesPathExist(parentPath)
            if(oldPathCheck["failedfolders"].length != 0){
                if(osPathSep == "\\"){
                    parentPath = 'C:/'
                }
                else{
                    parentPath = "/"
                }
            }
                if(toggleWarnings){
                request == Constants.databaseTreeViewTableId ? databaseTreeViewTable.editablePath.value = databaseTreeViewTable.editablePath.oldvalue : importTreeViewTable.editablePath.value = importTreeViewTable.editablePath.oldvalue
                document.getElementById('missingObjectModalBtn').click()
                const closeMissingObjectModalEl = document.getElementById('closeMissingObjectModal')
                if (closeMissingObjectModalEl) {
                    closeMissingObjectModalEl.onclick = function(e) {
                        FolderNavigation.executeFolderTreeRequest(request, parentPath, showfiles, folderPattern, true)
                    }
                }
                const closeMissingObjectModalBtnEl = document.getElementById('closeMissingObjectModalBtn')
                if (closeMissingObjectModalBtnEl) {
                    closeMissingObjectModalBtnEl.onclick = function(e) {
                        FolderNavigation.executeFolderTreeRequest(request, parentPath, showfiles, folderPattern, true)
                    }
                }
                document.getElementById('missingObjectModal').addEventListener('click', function(e) {
                    if(e.target.className == 'usa-modal-overlay') {
                        document.getElementById("closeMissingObjectModalBtn").click()
                    }
                })
            }
            return false
        }
        return true
    }

    /**Checks the file system to see if a folder or file exists. Returns a boolean */
    static async doesPathExist(path){
        try{
            if(path.constructor !== Array){
                path = new Array(path)
            }
            return fetch(fileCheckUrl, {
                method : 'POST',
                headers: {'Content-Type' : 'application/json'},
                body: JSON.stringify(path)}
            ).then(response => response.json()
            ).then(function(response){return response})
        }
        catch(e){
            if(e instanceof TypeError){
                return undefined
            }
            else{
                console.log(e.message)
            }
        }
    }
}
