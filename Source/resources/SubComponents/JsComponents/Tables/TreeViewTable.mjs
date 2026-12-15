import Table from './Table.mjs'
import BrowserStorageFunctions from '../BrowserStorageFunctions.mjs'
import { getFolderTreeRequest } from '../Constants.mjs'
import { sendRequest } from '../GeneralHelpers.mjs'
import DatabaseFunctions from '../DatabaseFunctions.mjs'
import FolderNavigation from '../FolderNavigation.mjs'
import { GlobalVariables } from '../Constants.mjs'

export default class TreeViewTable extends Table {
    constructor(tableId, headers, data, tableContainer, editablePathId, clickablePathId, searchInputFieldId, showFiles, caption, relatedCookie, relatedPageId, folderTreeRequestBtn, togglePageIds = [relatedPageId, "homePageContainer"]) {
        super(tableId, headers, data, tableContainer, caption)
        this.editablePathId = editablePathId
        this.clickablePathId = clickablePathId
        this.searchInputFieldId = searchInputFieldId
        this.showFiles = showFiles
        this.folderTreeRequestBtn = folderTreeRequestBtn
        this.togglePageIds = togglePageIds
        this.relatedCookie = relatedCookie
        this.relatedPage = document.getElementById(relatedPageId)
        this.requestLocation = null
        this.editablePath = document.getElementById(this.editablePathId)
        this.clickablePath = document.getElementById(this.clickablePathId)
        this.searchInputField = document.getElementById(this.searchInputFieldId)
        if((this.folderTreeRequestBtn != undefined && this.folderTreeRequestBtn != null) && (this.relatedCookie != undefined && this.relatedCookie != null)){
            for (const item in this.folderTreeRequestBtn) {
                const originalEl = document.getElementById(this.folderTreeRequestBtn[item])
                const clonedEl = originalEl.cloneNode(true)
                originalEl.replaceWith(clonedEl) // Remove any previous click events to avoid multiple calls
                //$(this.folderTreeRequestBtn[item]).off("click") //Remove any previous click events to avoid multiple calls
                clonedEl.addEventListener('click', () => {
                    this.initializeTreeView(this.tableId, this.relatedCookie)
                    $(`#${this.togglePageIds[0]}, #${this.togglePageIds[1]}`).toggle()
                })
            }
        }
    }

    populatePathNavigation(){
        let root = GlobalVariables.rootPath
        root = root.replaceAll('//', '/')
        root = root.replaceAll('/', '\\')
        var parentFolder = root.split('\\')
        //If the folder is empty or is only a \ then remove it from the list
        for(let folder in parentFolder){
            if(((parentFolder[folder] == "" || parentFolder[folder] == '\\' || parentFolder[folder] == '/') && osPathSep == "\\") //Windows Logic
            || (osPathSep == "/" && folder != 0 && parentFolder[folder] == "")){ //Non-windows logic
                parentFolder.splice(folder, 1)
            }
        }
        var separateParentFolders = parentFolder
        parentFolder = parentFolder.join(osPathSep)
        this.createClickablePath(separateParentFolders)
        this.populateEditablePath()
    }

    createClickablePath(folders){
        var folderPath = []
        let clickablePathContanier = document.getElementById(this.clickablePathId)
        clickablePathContanier.innerHTML = ""
        //Builds out the clickable items to navigate the folders
        //else
        for(let folder in folders){
            if((folders[folder] != "" && osPathSep == "\\") || osPathSep == "/") {
                let folderPathTemp
                let folderName = folders[folder]
                //Set the root on non-windows environments to properly display
                if(folderName == "" && osPathSep == "/") {
                    folderName = "/"
                }

                folderPath += folders[folder] + '/'
                if((folderPath.length > 3 && folderPath.substr(-1) == "/" && osPathSep == "\\") //Windows Logic
                || (osPathSep == "/" && folder != 0)){// Non-windows logic
                    folderPathTemp = folderPath.substr(0, folderPath.length -1)
                }
                else{
                    folderPathTemp = folderPath
                }
                // update search field placeholder text with current (last) folder name
                if(folder == folders.length - 1) {
                    document.getElementById(this.searchInputFieldId).placeholder = `Search ${folders[folder]}`
                }

                let clickablePathItem = document.createElement('li')

                let clickablePathItemLink = document.createElement('a')
                Object.assign(clickablePathItemLink, {
                    classList: 'usa-breadcrumb__link',
                    href: "#",
                    id: `${this.clickablePathId}${folder}`
                })
                clickablePathItemLink.setAttribute('tabindex', '0')
                let tableIdForHandler = this.tableId
                let pathForHandler = folderPathTemp
                let showFilesForHandler = this.showFiles
                clickablePathItemLink.addEventListener('click', function(e){
                    e.preventDefault()
                    FolderNavigation.executeFolderTreeRequest(tableIdForHandler, pathForHandler, showFilesForHandler)
                })
                clickablePathItemLink.addEventListener('keydown', function(e){
                    if (e.key == 'Enter' || e.key === ' ') {
                        e.preventDefault()
                        FolderNavigation.executeFolderTreeRequest(tableIdForHandler, pathForHandler, showFilesForHandler)
                    }
                })

                let clickablePathItemLinkText = document.createElement('span')
                Object.assign(clickablePathItemLinkText, {
                    innerHTML: folderName,
                })

                if(folder < folders.length - 1) {
                    clickablePathItemLink.append(clickablePathItemLinkText)
                    clickablePathItem.append(clickablePathItemLink)
                    clickablePathContanier.append(clickablePathItem)
                    Object.assign(clickablePathItem, {
                        classList: 'usa-breadcrumb__list-item',
                    })
                } else {
                    clickablePathItem.append(clickablePathItemLinkText)
                    clickablePathContanier.append(clickablePathItem)
                    Object.assign(clickablePathItem, {
                        classList: 'usa-breadcrumb__list-item usa-current',
                        ariaCurrent: 'page',
                    })
                }
            }
        }
    }

    populateEditablePath(){
        let rootTextbox  = document.getElementById(this.editablePathId)
        //Standardize path
        let path = GlobalVariables.rootPath.replaceAll("/", osPathSep)
        rootTextbox.textContent = path
        rootTextbox.value = path
    }

    populateTreeViewTable(){
        this.populatePathNavigation()
        this.buildTable()
        this.buildTableHeader()
        Object.assign(this.table, {
            classList: "usa-table usa-table--borderless",
            tabindex: "0",
        })
        this.folderSection = document.createElement('tbody')
        this.folderSection.setAttribute('id', `${this.tableId}FolderSection`)
        this.fileSection = document.createElement('tbody')
        this.fileSection.setAttribute('id', `${this.tableId}FileSection`)
        //Remove any trailing "/" the user may have placed.
        if(GlobalVariables.rootPath.endsWith("/")){
            GlobalVariables.rootPath = GlobalVariables.rootPath.slice(0,-1)
        }
        for(let row in this.data){
            let tr = document.createElement('tr')
            tr.setAttribute("id", `tr-row-id-${row}`)
            if(this.data[row].type != "File Folder" && !this.showFiles ){
                continue
            }
            row = this.data[row]
            let img = document.createElement("img")
            for(let column in row){
                let td
                let i = 0
                if(column == "name"){
                    td = document.createElement("th")
                    td.setAttribute("rowgroup", "1")
                    td.setAttribute("scope", "rowgroup")
                    td.prepend(img)
                }
                else if(column == "containsssurgo" || column == "nodes"){
                    //These are backend flags that do not need to be displayed to the user.
                    continue
                }
                else{
                    td = document.createElement('td')
                }
                td.textContent += row[column]
                td.setAttribute("tabindex", "0")
                if((column != "type" && column != "size" && this.showFiles == false) || this.showFiles == true){
                    tr.appendChild(td)
                }
                if(row.type == "File Folder"){
                    if(i == 0){
                        img.setAttribute("src", "/static/images/folderIcon.svg")
                        img.setAttribute("alt", "")
                    }
                    if(row.containsssurgo && (BrowserStorageFunctions.getLocalStorage("limitnavigationdepth") === "true" || BrowserStorageFunctions.getLocalStorage("limitnavigationdepth") == undefined)){
                        //If we are preventing navigation, do not set a click event and present a gray icon.
                        img.setAttribute("class", "treeViewFolderIcon filter-gray")
                        Object.assign(tr, {className: "disabledRow", title:"This folder contains SSURGO data"})
                        tr.firstChild.setAttribute("aria-describedby", "rowHasSSURGODataDesc")
                    }
                    else{
                        let tableId = this.tableId
                        let showFiles = this.showFiles
                        let targetPath = `${GlobalVariables.rootPath}/${row.name}`
                        td.addEventListener('click', function(e){
                            e.preventDefault()
                            FolderNavigation.executeFolderTreeRequest(tableId, targetPath, showFiles)
                        })
                        td.addEventListener("keydown", function(e) {
                            if (e.key == 'Enter' || e.key === ' ') {
                                FolderNavigation.executeFolderTreeRequest(tableId, `${GlobalVariables.rootPath}/${row.name}`, showFiles)
                            }
                        })
                        img.setAttribute("class", "treeViewFolderIcon filter-blue")
                    }
                    this.folderSection.appendChild(tr)
                }
                else{
                    if(row.type.toLowerCase() == "gpkg file" || row.type.toLowerCase() == "sqlite file"){
                        let fileExtension = row.type.toLowerCase().split(" ")[0]
                        let dbPath = `${GlobalVariables.rootPath}/${row.name}.${fileExtension}`
                        td.addEventListener('click', function(e){
                            //e.preventDefault()
                            DatabaseFunctions.selectDatabase(GlobalVariables.rootPath, dbPath)
                        })
                        td.addEventListener("keydown", function(e) {
                            if (e.key == 'Enter' || e.key === ' ') {
                                DatabaseFunctions.selectDatabase(GlobalVariables.rootPath, `${GlobalVariables.rootPath}/${row.name}.${fileExtension}`)
                            }
                        })
                        if(i == 0){
                            img.setAttribute("src", "/static/images/emptyDatabaseIcon.svg")
                            img.setAttribute("class", "treeViewDatabaseIcon")
                            img.setAttribute("alt", "")
                        }
                        this.fileSection.appendChild(tr)
                    }
                }
                tr.firstElementChild.prepend(img)
                i++;
            }
        }
        this.table.appendChild(this.folderSection)
        this.table.appendChild(this.fileSection)
    }

    treeViewContainsSsurgo(elementId){
        if(this.data == undefined){
            //If there are no rows inside of the data, do not display a message.
            document.getElementById(elementId).setAttribute("hidden", true)
        }
        for(let row in this.data){
            if(this.data[row].containsssurgo === true){
                document.getElementById(elementId).removeAttribute("hidden")
                break
            }
            else{
                document.getElementById(elementId).setAttribute("hidden", true)
            }
        }
    }
    /**Check if cookie exists, otherwise set default value. Then send request to the python server.*/
    async initializeTreeView(request, cookie){
        let path = BrowserStorageFunctions.getLocalStorage(cookie)
        let pathCheck = await FolderNavigation.doesPathExist(path)
        if(path != undefined && pathCheck["failedfolders"].length ==0){
            path = BrowserStorageFunctions.getLocalStorage(cookie)
        }
        //Set default location based on OS
        else if(osPathSep == "\\"){
            path = 'C:\\'
        }
        else{
            path = "/"
        }
        this.requestLocation = request
        GlobalVariables.rootPath = path.replaceAll('\\', '/')
        GlobalVariables.rootPath = GlobalVariables.rootPath.replaceAll ('//', '/')
        let limitnavigationdepth
        let maxdepth
        let showFiles
        if(request == importTreeViewTableId){
            if(BrowserStorageFunctions.getLocalStorage("limitnavigationdepth") != undefined){
                limitnavigationdepth = BrowserStorageFunctions.getLocalStorage("limitnavigationdepth") === "true"
            }
            else{
                limitnavigationdepth = true
            }
            maxdepth = 1
            showFiles = false
            selectLimitNavigationOptions(limitnavigationdepth)
        }
        else if(request == downloadTreeViewTableId){
            maxdepth = 1
            showFiles = false
        }
        else{
            maxdepth = 0
            limitnavigationdepth = false
            showFiles = true
        }
        let data = {'request': getFolderTreeRequest, 'path': GlobalVariables.rootPath, 'folderpattern' : "", 'ignorefoldercase': true,
            'filepattern' : "", 'ignorefilecase': true, 'showfiles': showFiles, 'maxdepth': maxdepth}
        //await sendData(data)
        const response = await sendRequest(data)
        let search = document.getElementById("databaseSearchText")
        this.searchInputField.addEventListener('change', () => {
            FolderNavigation.executeFolderTreeRequest(this.tableId, GlobalVariables.rootPath, false, updatedValue(this.searchInputFieldId))
        })
        this.data = response.nodes
        this.populateTreeViewTable()
        if(this.requestLocation == importTreeViewTableId){
            this.treeViewContainsSsurgo("hasSsurgoDataMessage")
            $(`#selectSsurgoFolderFinalizeBtn`).off("click") //Remove any previous click events to avoid multiple calls
            $(`#selectSsurgoFolderFinalizeBtn`).on("click", function(){
                FolderNavigation.selectSSAParentFolder(GlobalVariables.rootPath, true, $("#skipPretestsCheckbox").is(":checked"))
                $("#selectSSAPage, #homePageContainer").toggle()
            })
            //document.getElementById("selectSsurgoFolderFinalizeBtn").addEventListener("click", () => {FolderNavigation.selectSSAParentFolder(rootPath)})
            // Skip pre-tests is a checkbox, not a shortcut. Ticking it shows a warning first.
            $("#skipPretestsCheckbox").off("change")
            $("#skipPretestsCheckbox").on("change", function(){
                const box = this
                if (!box.checked) {
                    return
                }
                box.checked = false
                const warning = document.createElement("div")
                warning.setAttribute("role", "dialog")
                warning.setAttribute("aria-modal", "true")
                Object.assign(warning.style, {
                    position: "fixed", top: "0", right: "0", bottom: "0", left: "0",
                    backgroundColor: "rgba(27, 27, 27, 0.55)", zIndex: "10000",
                    display: "flex", alignItems: "center", justifyContent: "center"
                })
                warning.innerHTML = `
                    <div style="background-color:#ffffff;padding:1.5rem 2rem;width:min(32rem, 90vw);border-top:0.5rem solid #b50909;font-family:inherit;color:#1b1b1b;">
                        <h2 style="font-size:1.3rem;font-weight:700;margin:0 0 0.75rem;">Skip pre-tests?</h2>
                        <p style="margin:0 0 1rem;">Pre-tests help check the quality of the SSURGO files. We recommend you let them run.</p>
                        <div style="display:flex;gap:0.75rem;flex-wrap:wrap;">
                            <button id="keepPretestsBtn" type="button" class="usa-button">Keep pre-tests (recommended)</button>
                            <button id="confirmSkipPretestsBtn" type="button" class="usa-button usa-button--secondary">Skip anyway</button>
                        </div>
                    </div>`
                document.body.appendChild(warning)
                warning.querySelector("#keepPretestsBtn").focus()
                warning.querySelector("#keepPretestsBtn").addEventListener("click", () => warning.remove())
                warning.querySelector("#confirmSkipPretestsBtn").addEventListener("click", () => {
                    box.checked = true
                    warning.remove()
                })
            })
        }
        else if(this.requestLocation == downloadTreeViewTableId){
            this.treeViewContainsSsurgo("hasSsurgoDataMessage")
        }
    }
}
