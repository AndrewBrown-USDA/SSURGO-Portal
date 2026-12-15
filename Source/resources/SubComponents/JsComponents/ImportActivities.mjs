import * as Constants from './Constants.mjs'
import BrowserStorage from './BrowserStorageFunctions.mjs'
import { importTable } from './Tables/TableInstances.mjs'
import { sendRequest } from './GeneralHelpers.mjs'
import DatabaseFunctions from './DatabaseFunctions.mjs'
import FolderNavigation from './FolderNavigation.mjs'

export default class ImportActivities{
    constructor(){
        importTable.duplicateSSAs = {}
    }

    static buildImportTable(table = importTable){
        let data = importTable.sortImportTableData()
        importTable.buildTable()
        document.getElementById(importTable.tableId).classList.remove("table-hover")
        if(Constants.GlobalVariables.folderPath == null){
            document.getElementById("importAdvancedOptionsBtn").disabled = true
        }
        else{
            document.getElementById("importAdvancedOptionsBtn").disabled = false
        }
        importTable.buildCheckboxTableHeader(true)
        // Keep a single previous-selection index for the whole table so shift-selections
        // use the last selected checkbox across tbodies.
        let prevSelRowIdxImport = 0
        for(const subData in data){
            let tableBody = document.createElement('tbody')
            const rowData = data[subData]
            if(rowData.preteststatus){
                let row = importTable.setSelectCheckbox(rowData.preteststatus, tableBody, rowData.childfoldername, rowData, true)
                row.firstChild.setAttribute("rowspan", Object.keys(data[subData].areasymbols).length)
                row.firstChild.setAttribute("scope", "rowgroup")
                // select rows in table
                tableBody.addEventListener("click",  function(e) { importTable.shiftRowSelect(e, true) })
                    /*function(e) {
                    const allImportTableRows = document.querySelectorAll(`#${importTable.tableId} tbody .folderCheckbox`)

                    const getCheckboxIndex = (evt) => {
                        const tbody = evt.target && evt.target.closest ? evt.target.closest('tbody') : null
                        if(!tbody) return -1
                        const cb = tbody.querySelector('.folderCheckbox')
                        if(!cb) return -1
                        return Array.prototype.indexOf.call(allImportTableRows, cb)
                    }

                    if(e.shiftKey) {
                        const currRowIdxImport = getCheckboxIndex(e)
                        if(currRowIdxImport < 0) return
                        // If there's no previous selection, use current as start so shift doesn't default to index 0
                        if(prevSelRowIdxImport === null) prevSelRowIdxImport = currRowIdxImport
                        importTable.multiRowSelect(e, allImportTableRows, prevSelRowIdxImport, currRowIdxImport)
                        return
                    }

                    // Select checkbox when targeted (keyboard access) - set prevSelRowIdxImport (starting index)
                    if(e.target && e.target.type == 'checkbox') {
                        prevSelRowIdxImport = getCheckboxIndex(e)
                        return
                    }

                    // Select checkbox when checkbox cell is clicked - set prevSelRowIdxImport (starting index)
                    if(e.target && e.target.matches && e.target.matches('.usa-checkbox__label')) {
                        prevSelRowIdxImport = getCheckboxIndex(e)
                        const cb = allImportTableRows[prevSelRowIdxImport]
                        if(cb) {
                            cb.click()
                        }
                        return
                    }

                    // Select checkbox on click anywhere in the row - set prevSelRowIdxImport (starting index)
                    if(e.target && e.target.type !== 'checkbox') {
                        prevSelRowIdxImport = getCheckboxIndex(e)
                        const cb = allImportTableRows[prevSelRowIdxImport]
                        if(cb) {
                            cb.click()
                        }
                        return
                    }*/

                tableBody.setAttribute("id", rowData.childfoldername)
                //For each value within rowData
                for(const cell in rowData){
                    let cellValue;
                    let colText = document.createTextNode(cellValue)
                    if(cell == "childfoldername"){
                        cellValue = rowData[cell]
                        let col = document.createElement('th')
                        col.setAttribute("rowspan", Object.keys(data[subData].areasymbols).length)
                        col.setAttribute("scope", "rowgroup")
                        let colText = document.createTextNode(cellValue)
                        ImportActivities.displayDuplicateSSA(rowData, col)
                        ImportActivities.saveDuplicateSSA(rowData)
                        col.appendChild(colText)
                        row.appendChild(col)
                    }
                    /*Logic to build out subsections of the table. This will place each folder and the associated areas within the folder in its own tbody.*/
                    else if(cell == "areasymbols"){
                        let currentAreas = 0
                        for(const area in rowData.areasymbols){
                            cellValue = area
                            let col = document.createElement('td')
                            //If a folder has more than 1 associated areas, place two empty td's to format table correctly.
                            if(currentAreas > 0){
                                row = document.createElement('tr')
                                tableBody.appendChild(row)
                            }
                            let colText = document.createTextNode(cellValue)
                            col.appendChild(colText)
                            row.appendChild(col)
                            //For each attribute within the areasymbol build out the table row
                            for(const value in rowData.areasymbols[area]){
                                cellValue = rowData.areasymbols[area][value]
                                if((value =="dbversion" || value == "fileversion") && cellValue !=""){
                                    cellValue = formatDate(cellValue)
                                }
                                let col = document.createElement('td')
                                let colText = document.createTextNode(cellValue)
                                col.appendChild(colText)
                                row.appendChild(col)
                                //Logic to populate the Exists in database column
                                if(value =="fileversion"){
                                    let inDatabaseCol = document.createElement('td')
                                    row.appendChild(inDatabaseCol)

                                    //Value does not exist in the database
                                    if(rowData.areasymbols[area]["dbversion"] == ""){
                                        //Set value for sorting and 508 reasons
                                        inDatabaseCol.setAttribute("value", "Not in Database")
                                        continue
                                    }

                                    //Add checkmark tooltip
                                    let tooltipSpan = document.createElement('span')
                                    tooltipSpan.setAttribute('class', 'usa-tooltip')
                                    inDatabaseCol.appendChild(tooltipSpan)
                                    let img = document.createElement('img')
                                    tooltipSpan.appendChild(img)
                                    Object.assign(img, {
                                        classList: 'usa-tooltip__trigger green-check-icon',
                                        dataPosition: 'bottom',
                                        tabindex: '0',
                                    })
                                    let tooltipMessage = document.createElement('span')
                                    Object.assign(tooltipMessage, {
                                        classList: 'usa-tooltip__body usa-tooltip__body--bottom',
                                        role: 'tooltip',
                                        ariaHidden: 'true',
                                    })
                                    //Database version and Folder version match
                                    if(rowData.areasymbols[area]["fileversion"] == rowData.areasymbols[area]["dbversion"]){
                                        img.setAttribute("src", "/static/images/checkmarkFilled.svg")
                                        img.setAttribute("alt", "SSURGO folder version date matches the SSURGO database version date.")
                                        img.classList.add("filter-green")
                                        tooltipMessage.innerHTML = "SSURGO folder version \r date matches the \r SSURGO database \r version date."
                                        inDatabaseCol.setAttribute("value", "Versions match")
                                    }
                                    //Database version and Folder verion do NOT match
                                    else{
                                        img.setAttribute("src", "/static/images/warningIcon.svg")
                                        img.setAttribute("alt", "SSURGO folder version date does NOT match the SSURGO database version date.")
                                        inDatabaseCol.setAttribute("value", "Versions do not match")
                                        tooltipMessage.innerHTML = "SSURGO folder version \r date does NOT match \r the SSURGO database \r version date."
                                    }
                                    tooltipSpan.appendChild(tooltipMessage)
                                }
                            }
                            currentAreas++
                        }
                    }
                }
            tableBody.appendChild(row)
            }
            else{
                ImportActivities.populateErrorMessage(rowData, true)
                // If checkboxes were previously selected, but no longer pass the pre-test, we need to remove them
                // from the importTable.selectedCheckboxes Array. This only applies to the Import SSURGO Data Table.
                if (importTable.selectedCheckboxes != null && importTable.selectedCheckboxes.includes(rowData.childfoldername)) {
                    let index = importTable.selectedCheckboxes.indexOf(rowData.childfoldername)
                    importTable.selectedCheckboxes.splice(index, 1)
                }
            }
        }
        document.getElementById(importTable.counterId).innerHTML = `${importTable.selectedCheckboxes.length} out of ${importTable.totalRows} selected`
        ImportActivities.populateDuplicateMessage()
    }
    /**Allow the user to navigate from the download confirmation page to the import table. */
    static downloadToImportTable(downloadPath, skipPretests = false){
        $('#selectDownloadPageBackBtn').click()
        $('#downloadPageBackBtn').click()
        FolderNavigation.selectSSAParentFolder(downloadPath, true, skipPretests)
    }



    static getTotalFolders(folders){
    importTable.errorFolders = 0
    importTable.totalRows = 0
    for(const item in folders){
        if(folders[item].preteststatus){
            importTable.totalRows += 1
        }
        else{
            importTable.errorFolders += 1
        }
        }
    }/**Adds info icon to columns sharing duplicate area symbols */
    static displayDuplicateSSA(folderResponse, column){
        if("sharedSSAs" in folderResponse){
            //Adding an icon to the table row
            let infoTooltipSpan = document.createElement('span')
            infoTooltipSpan.setAttribute('class', 'usa-tooltip')

            const img = document.createElement("img")
            Object.assign(img, {
                src: '/static/images/infoIcon.svg',
                alt: 'duplicate areasymbol warning ',
                classList: 'infoIcon usa-tooltip__trigger',
                dataPosition: 'bottom',
                tabindex: '0',
            })

            let infoTooltipText = document.createElement('span')
            Object.assign(infoTooltipText, {
                classList: 'usa-tooltip__body usa-tooltip__body--bottom is-visible',
                role: 'tooltip',
                ariaHidden: 'true',
                innerHTML: 'This folder shares common \r area symbol(s) with \r another folder(s)',
            })

            // img.setAttribute("src", "/static/images/infoIcon.svg")
            // img.setAttribute("alt", "duplicate areasymbol warning ")
            // img.setAttribute("title", "This folder shares common \r area symbol(s) with \r another folder(s)")
            // img.setAttribute("class", "infoIcon")
            // column.appendChild(img)

            infoTooltipSpan.appendChild(img)
            infoTooltipSpan.appendChild(infoTooltipText)
            column.appendChild(infoTooltipSpan)
        }
    }

    /**Saves the duplicate area symbols into an accessable variable */
    static saveDuplicateSSA(folderResponse){
        if("sharedSSAs" in folderResponse ){
            for(const ssa in folderResponse.sharedSSAs){
                    if(!(ssa in duplicateSSAs)){
                        duplicateSSAs[ssa] = [folderResponse.childfoldername]
                    }
                    else{
                        duplicateSSAs[ssa].push(folderResponse.childfoldername)
                    }
            }
        }
    }

    /**Creates duplicate area message */
    static populateDuplicateMessage(){
        for(const ssa in duplicateSSAs) {
            let alertMessage = `${ssa} is found in the following folders: ${duplicateSSAs[ssa].join(', ') }`
            populateAlertBtnAccordions("info", alertMessage, document.getElementById("duplicateDiv"))
        }
    }

    /**Creates the error message for folders that fail pretest */
    static populateErrorMessage(rowData, isPretest) {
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

}
