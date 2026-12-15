import Table from './Table.mjs'
import * as Constants from '../Constants.mjs'
import { checkSurveyAreas } from '../../../services/sdaService.mjs'

export default class CheckboxTable extends Table {
    constructor(tableId, headers, data, tableContainer, selectAllId, selectAllLabel, selectAllTitle, actionButton, checkboxId, checkboxClass, counterId, caption, outdatedSsaToggleId, outdatedSsaInfoTextId, nonExistingSsaToggleId, nonExistingSsaInfoTextId){
        //tableId must match the name of the class object that will be created.
            // I.E. let importTable = {tableId = importTable}
        super(tableId, headers, data, tableContainer, caption)
        this.selectAllId = selectAllId
        this.selectAllLabel = selectAllLabel
        this.selectAllTitle = selectAllTitle
        this.actionButton = actionButton
        this.checkboxId = checkboxId
        this.checkboxClass = checkboxClass
        this.counterId = counterId
        this.totalRows = 0
        this.selectedCheckboxes = []
        this.outdatedSsaToggle = document.getElementById(outdatedSsaToggleId)
        this.outdatedSsaInfoText = document.getElementById(outdatedSsaInfoTextId)
        this.nonExistingSsaToggle = document.getElementById(nonExistingSsaToggleId)
        this.nonExistingSsaInfoText = document.getElementById(nonExistingSsaInfoTextId)
        this.prevSelRowIdxImport = 0
        this.shiftRowSelect = this.shiftRowSelect.bind(this)
    }

    buildCheckboxTableHeader(targetTbody = false){
        this.table.appendChild(this.thead)
        this.thead.innerHTML = ""
        let row = document.createElement('tr')
        this.thead.appendChild(row)
        let selectColumn = document.createElement('th')
        selectColumn.setAttribute("scope", "col")
        selectColumn.setAttribute("role", "columnheader")
        selectColumn.setAttribute("aria-label", "Select all rows")
        selectColumn.setAttribute("class", "usa-checkbox")
        row.appendChild(selectColumn)

        let selectColumnItem = document.createElement('input')
        Object.assign(selectColumnItem, {
            classList: 'usa-checkbox__input',
            type: 'checkbox',
            id: this.selectAllId,
            ariaLabel: this.selectAllLabel,
            title: this.selectAllTitle,
        })

        let selectColumnLabel = document.createElement('span')
        Object.assign(selectColumnLabel, {
            classList: 'usa-checkbox__label',
            role: 'checkbox',
        })
        selectColumnItem.addEventListener('change', () => { this.selectDeselectAll(targetTbody) })
        selectColumnLabel.addEventListener('click', () => { this.selectDeselectAll(targetTbody) })
        selectColumnLabel.setAttribute('aria-labelledby', this.selectAllId)

        selectColumn.appendChild(selectColumnItem)
        selectColumn.appendChild(selectColumnLabel)
        addEnterEventListener(selectColumnItem)
        for(let head in this.headers){
            let col = document.createElement('th')
            col.setAttribute("scope", "col")
            row.appendChild(col)
            let colText = document.createTextNode(head)
            col.appendChild(colText)
            const colAction = this.headers[head][0]
            if (typeof colAction === 'function') {
                col.addEventListener('click', colAction)
            } else if (typeof colAction === 'string') {
                col.addEventListener('click', () => { CheckboxTable.executeColAction(colAction) })
            }
            // Commenting out code for tooltips in table col header
            // if(this.headers[head][1] != ""){    //header tooltip
            //     let tooltipSpan = document.createElement('span')
            //     tooltipSpan.setAttribute('class', 'usa-tooltip')
            //     col.appendChild(tooltipSpan)


            //     let tooltipBtn = document.createElement('span')
            //     Object.assign(tooltipBtn, {
            //         classList: 'usa-tooltip__trigger',
            //         dataPosition: 'bottom',
            //         tabindex: '0',
            //         innerHTML: head,
            //     })
            //     tooltipSpan.appendChild(tooltipBtn)

            //     let tooltipMessage = document.createElement('span')
            //     Object.assign(tooltipMessage, {
            //         classList: 'usa-tooltip__body usa-tooltip__body--bottom',
            //         role: 'tooltip',
            //         ariaHidden: 'true',
            //         innerHTML: this.headers[head][1],
            //     })
            //     tooltipSpan.appendChild(tooltipMessage)
            // }
            addButtonFunctionality(col)
            col.setAttribute("role", "columnheader button")
            // Put the sort arrow inside a button so sortTable can target `th>button>img`.
            let btn = document.createElement('button')
            btn.setAttribute('type', 'button')
            btn.setAttribute('class', 'table-header-button')
            let img = document.createElement('img')
            img.setAttribute('alt', '')
            img.setAttribute('src', '/uswds/img/usa-icons/sort_arrow.svg')
            btn.appendChild(img)
            col.appendChild(btn)
        }
    }

    /**
     * Safely execute a simple function-call string like: fnName(arg1, 'arg2', 3, true)
     * Supports numbers, booleans, and quoted strings. Falls back to calling a global
     * function with no args if the string contains only an identifier.
     */
    static executeColAction(actionString){
        if(!actionString || typeof actionString !== 'string') return
        try{
            // match functionName(arg1, arg2)
            const fnMatch = actionString.match(/^\s*([\w$]+)\s*\((.*)\)\s*$/)
            let fnName, argsPart
            if(fnMatch){
                fnName = fnMatch[1]
                argsPart = fnMatch[2].trim()
            } else {
                // maybe it's just a function name
                fnName = actionString.trim()
                argsPart = ''
            }

            const parseArg = (s) => {
                const str = s.trim()
                if(str === 'true') return true
                if(str === 'false') return false
                if(str === 'null') return null
                if(str === 'undefined') return undefined
                // quoted string
                if((str.startsWith("'") && str.endsWith("'")) || (str.startsWith('"') && str.endsWith('"'))){
                    return str.slice(1, -1)
                }
                // number
                if(!isNaN(Number(str))) return Number(str)
                // fallback to global variable if available
                return (globalThis && globalThis[str] !== undefined) ? globalThis[str] : str
            }

            const parseArgsList = (s) => {
                const args = []
                if(s === '') return args
                let cur = ''
                let inQuote = null
                for(let i = 0; i < s.length; i++){
                    const ch = s[i]
                    if(inQuote){
                        cur += ch
                        if(ch === inQuote && s[i-1] !== '\\'){
                            inQuote = null
                        }
                        continue
                    }
                    if(ch === '"' || ch === "'"){
                        inQuote = ch
                        cur += ch
                        continue
                    }
                    if(ch === ','){
                        args.push(cur)
                        cur = ''
                        continue
                    }
                    cur += ch
                }
                if(cur.length) args.push(cur)
                return args.map(a => parseArg(a))
            }

            const fn = (globalThis && globalThis[fnName]) || (typeof window !== 'undefined' && window[fnName]) || null
            const args = parseArgsList(argsPart || '')
            if(typeof fn === 'function'){
                fn(...args)
            } else {
                // nothing to call; ignore silently
            }
        }catch(err){
            console.error('Failed to execute column action', err)
        }
    }

    /**Sets the attributes of select checkboxes. Must be called within a for loop. Returns row.*/
    setSelectCheckbox(appendToTable, tableBody, checkboxName, rowData, targetTbody = false){
        let row = document.createElement('tr')
        let col = document.createElement('th')
        col.setAttribute("class", "usa-checkbox")
        this.table.appendChild(tableBody)
        let checkbox = document.createElement('input')
        Object.assign(checkbox, {
            type: 'checkbox',
            classList: `${this.checkboxClass} customCheckbox usa-checkbox__input`,
            id: this.checkboxId + checkboxName,
            ariaLabel: this.checkboxId + checkboxName,
        })
        checkbox.addEventListener('change', () => { this.getSelectedCheckboxes(targetTbody) })
        addEnterEventListener(checkbox)

        let checkboxLabel = document.createElement('span')
        Object.assign(checkboxLabel, {
            classList: 'usa-checkbox__label',
            role: 'checkbox',
        })
        checkboxLabel.setAttribute('aria-labelledby', this.checkboxId + checkboxName)

        if(appendToTable){
            tableBody.appendChild(row);
            row.appendChild(col)
            col.appendChild(checkbox)
            col.appendChild(checkboxLabel)
            // If Tabular only checkbox is selected, prechecks get reexecuted & the table is repainted.
            // In order to keep the UI updated with the rows that were selected, we have to re-check the
            // checkboxes and reapply the styling.
            if (importTable.selectedCheckboxes != null && importTable.selectedCheckboxes.includes(rowData.childfoldername))
            {
                checkbox.setAttribute('checked', 'true')
                checkbox.parentNode.parentNode.parentNode.setAttribute('style', 'background: #D4E2F2; border-bottom-color: #6c757d;')
            }
            return row
        }
    }

    /**Return list of selected checkbox, then create JSON object to return to server. */
    getSelectedCheckboxes(targetTbody = false){
        let table = document.getElementById(this.tableId)
        let checkBoxes = table.getElementsByClassName(this.checkboxClass)
        this.selectedCheckboxes = []
        for(var i = 0; i < checkBoxes.length; i++){
            if(checkBoxes[i].checked){
                let selectedName = checkBoxes[i].id
                this.selectedCheckboxes.push(selectedName.replace(this.checkboxId, ''))
                if(targetTbody){
                    checkBoxes[i].parentNode.parentNode.parentNode.setAttribute('style', 'background: #D4E2F2; border-bottom-color: #6c757d;')
                }
                else{
                    checkBoxes[i].parentNode.parentNode.setAttribute('style', 'background: #D4E2F2; border-bottom-color: #6c757d;')
                }
            }
            else{
                if(targetTbody){
                    checkBoxes[i].parentNode.parentNode.parentNode.setAttribute('style', 'border-bottom-color: #dee2e6;')
                }
                else{
                    checkBoxes[i].parentNode.parentNode.setAttribute('style', 'border-bottom-color: #dee2e6;')
                }
            }
            document.getElementById(this.counterId).innerHTML = `${this.selectedCheckboxes.length} out of ${this.totalRows} selected`
            if(this.selectedCheckboxes < 1){
                this.actionButton.disabled = true
            }
            else{
                this.actionButton.disabled = false
            }
        }
    }

    selectDeselectAll(targetTbody = false){
        let master = document.getElementById(this.selectAllId)
        let checkboxes = document.getElementsByClassName(this.checkboxClass)
        $(`#${this.selectAllId}`).trigger('click')
        if(master.checked){
            for(var i=0; i<checkboxes.length; i++){
                if(checkboxes[i].type=='checkbox'){
                    checkboxes[i].checked=true;
                }
            }
        }
        else{
            for(var i=0; i<checkboxes.length; i++){
                if(checkboxes[i].type=='checkbox'){
                    checkboxes[i].checked=false
                }
            }
        }
        this.getSelectedCheckboxes(targetTbody)
    }
    static async checkDataFreshness(records){
        const localRecords = Object.entries(records).map(([key, value]) => {
            value['areaSymbol'] = key;
            return value;
        });
        return await checkSurveyAreas(localRecords, Constants.SDA_POSTREST_URL);
    }

    async displaySsaDiscrepencyNotifications() {
        let discrepencies = await CheckboxTable.checkDataFreshness(this.data)
        this.outdatedSSAs = []
        this.nonExistingSSAs = []
        this.outdatedSsaToggle.nextElementSibling.innerHTML = ''
        this.nonExistingSsaToggle.nextElementSibling.innerHTML = ''

        if(discrepencies && discrepencies.versionMismatch.length > 0){
            this.outdatedSSAs = discrepencies.versionMismatch
            this.setOutdatedSsaDisplay()
            this.populateOutdatedSsaMessage()
        } else {
            this.outdatedSsaToggle.setAttribute('style', 'display: none')
        }

        if(discrepencies && discrepencies.missingOnServer.length > 0){
            this.nonExistingSSAs = discrepencies.missingOnServer
            this.setNonExistingSsaDisplay()
            this.populateNonExistingSsaMessage()
        } else {
            this.nonExistingSsaToggle.setAttribute('style', 'display: none')
        }
    }

    setOutdatedSsaDisplay() {
        if(this.outdatedSSAs.length > 0){
            this.outdatedSsaToggle.removeAttribute('style')
        }
        else{
            this.outdatedSsaToggle.setAttribute('style', 'display: none')
        }

        if(this.outdatedSsaInfoText.lastChild && this.outdatedSsaInfoText.lastChild.tagName == "P"){
            this.outdatedSsaInfoText.lastElementChild.remove()
        }
        let p = document.createElement('p')
        Object.assign(p, {
            classList: 'usa-alert__text',
            innerHTML: `Your database contains ${this.outdatedSSAs.length} outdated soil survey area(s). It is recommended that you delete the data from your database and download newer data. Click this message to view affected areas.`,
        })
        this.outdatedSsaInfoText.appendChild(p)
    }

    setNonExistingSsaDisplay() {
        if(this.nonExistingSSAs.length > 0){
            this.nonExistingSsaToggle.removeAttribute('style')
        }
        else{
            this.nonExistingSsaToggle.setAttribute('style', 'display: none')
        }

        if(this.nonExistingSsaInfoText.lastChild && this.nonExistingSsaInfoText.lastChild.tagName == "P"){
            this.nonExistingSsaInfoText.lastElementChild.remove()
        }
        let p = document.createElement('p')
        Object.assign(p, {
            classList: 'usa-alert__text',
            innerHTML: `Your database contains ${this.nonExistingSSAs.length} soil survey area(s) that no longer exist(s). If you need help finding replacement data, contact the Soils Hotline. Click this message to view affected areas.`,
        })
        this.nonExistingSsaInfoText.appendChild(p)
    }

    populateOutdatedSsaMessage(){
        for(let ssa in this.outdatedSSAs) {
            let alertMessage = `${this.outdatedSSAs[ssa]} is outdated.`
            populateAlertBtnAccordions("info", alertMessage, this.outdatedSsaToggle.nextElementSibling)
        }
    }

    /**Creates no longer existing area message */
    populateNonExistingSsaMessage(){
        for(let ssa in this.nonExistingSSAs) {
            let alertMessage = `${this.nonExistingSSAs[ssa]} no longer exists.`
            populateAlertBtnAccordions("info", alertMessage, this.nonExistingSsaToggle.nextElementSibling)
        }
    }

    /**Select multiple rows when shift key is held */
    multiRowSelect(e, allTableRows, prevSelectedRowIdx, currRowIdx) {
        let fromRowIdx, toRowIdx
        if(prevSelectedRowIdx < currRowIdx) {
            fromRowIdx = prevSelectedRowIdx
            toRowIdx = currRowIdx
        } else {
            fromRowIdx = currRowIdx
            toRowIdx = prevSelectedRowIdx
        }
        for(let i = fromRowIdx; i < toRowIdx + 1; i++) {
            if(!allTableRows[i].checked) {
                // Use native click to toggle and fire default behavior
                allTableRows[i].click()
            }
        }
    }

    shiftRowSelect(e, targetTbody = false) {
        let targetEl
        if(targetTbody) {
            targetEl = 'tbody'
        }
        else{
            targetEl = 'tr'
        }
        const allTableRows = document.querySelectorAll(`#${this.tableId} ${targetEl} .${this.checkboxClass}`)
        const getCheckboxIndex = (evt) => {
            const tbody = evt.target && evt.target.closest ? evt.target.closest(targetEl) : null
            if(!tbody) return -1
            const cb = tbody.querySelector(`.${this.checkboxClass}`)
            if(!cb) return -1
            return Array.prototype.indexOf.call(allTableRows, cb)
        }

        if(e.shiftKey) {
            const currRowIdxImport = getCheckboxIndex(e)
            if(currRowIdxImport < 0) return
            // If there's no previous selection, use current as start so shift doesn't default to index 0
            if(this.prevSelRowIdxImport === null) this.prevSelRowIdxImport = currRowIdxImport
            this.multiRowSelect(e, allTableRows, this.prevSelRowIdxImport, currRowIdxImport)
            return
        }

        // Select checkbox when targeted (keyboard access) - set prevSelRowIdxImport (starting index)
        if(e.target && e.target.type == 'checkbox') {
            this.prevSelRowIdxImport = getCheckboxIndex(e)
            return
        }

        // Select checkbox when checkbox cell is clicked - set prevSelRowIdxImport (starting index)
        if(e.target && e.target.matches && e.target.matches('.usa-checkbox__label')) {
            this.prevSelRowIdxImport = getCheckboxIndex(e)
            const cb = allTableRows[this.prevSelRowIdxImport]
            if(cb) {
                cb.click()
            }
            return
        }

        // Select checkbox on click anywhere in the row - set prevSelRowIdxImport (starting index)
        if(e.target && e.target.type !== 'checkbox') {
            this.prevSelRowIdxImport = getCheckboxIndex(e)
            const cb = allTableRows[this.prevSelRowIdxImport]
            if(cb) {
                cb.click()
            }
            return
        }
    }
}